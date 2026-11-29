"""Kafka-backed data source for the BFF.

Consumes only processed Condense outputs and serves views of them. It never computes road
quality, hazards or routes (that stays in Condense), and never exposes Kafka credentials.

Inputs
  * `rqi_segment` events  (KAFKA_RQI_TOPIC)      -> latest revision per (run, segment, direction)
  * `matched_position`    (KAFKA_MATCHED_TOPIC)  -> latest position per (run, asset)
  * `route_costs` and `alert` events (KAFKA_DECISIONS_TOPIC, optional): ranked routes, delivery SLA and alerts
    produced by the Condense `decide` stage
  * truth-free reference geometry from config/reference-segments.dev.json plus route-only roads from
    config/route-network.dev.json (bundled map)

There is no hazard/alert stage yet, so hazards and alerts are reported as unavailable instead of
being derived here. Freshness is evaluated at read time against payload `expires_at` on the
scenario clock (largest event time seen); an expired score is never shown as fresh.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from adapters.condense.kafka_config import (
    ConfigurationError, check_resources, connection_settings, error_label,
)
from api.ops import load_truth
from core.contracts import validate

log = logging.getLogger('bff.kafka')
ROOT = Path(__file__).resolve().parent.parent
REFERENCE_PATH = ROOT / 'config' / 'reference-segments.dev.json'
NETWORK_PATH = ROOT / 'config' / 'route-network.dev.json'
NOTE = 'Synthetic development data via Kafka. Scoring parameters are PROPOSED, not validated.'
VEHICLE_TTL_S = 120.0  # scenario seconds without a position before a vehicle is no longer "live"
MATCHED_TAIL = 2000    # bound replay of the high-volume position topic per partition
ALGO_NOTE_ZERO = 'RQI 0 is the maximum proposed speed penalty, not measured physical roughness.'


def _dt(iso: str | None) -> datetime | None:
    if not iso:
        return None
    return datetime.fromisoformat(iso.replace('Z', '+00:00'))


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def _hav_m(a, b) -> float:
    import math
    r = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def load_reference(path: Path = REFERENCE_PATH, network: dict | None = None) -> dict[tuple[str, str], dict[str, Any]]:
    """Truth-free directed road map. Keyed by (segment_id, direction_id)."""
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for env in json.loads(path.read_text()):
        p = env['payload']
        poly = p['polyline']
        out[(env['segment_id'], env['direction_id'])] = {
            'segment_id': env['segment_id'], 'direction_id': env['direction_id'],
            'road_type': p['road_type'], 'length_km': p['length_km'],
            'length_m': sum(_hav_m(poly[i], poly[i + 1]) for i in range(len(poly) - 1)),
            'polyline': poly, 'in_city': False, 'geometry_version': p['geometry_version'],
            'next': [(n['segment_id'], n['direction_id']) for n in p.get('next_segments', [])],
        }
    if network is not None or path == REFERENCE_PATH:  # route-only roads: drawn, but nothing has driven them
        net = json.loads(NETWORK_PATH.read_text()) if network is None else network
        for seg in net.get('segments', []):
            poly = seg['polyline']
            out[(seg['segment_id'], seg['direction_id'])] = {
                'segment_id': seg['segment_id'], 'direction_id': seg['direction_id'], 'road_type': seg['road_type'],
                'length_m': sum(_hav_m(poly[i], poly[i + 1]) for i in range(len(poly) - 1)),
                'length_km': round(sum(_hav_m(poly[i], poly[i + 1]) for i in range(len(poly) - 1)) / 1000, 3),
                'polyline': poly, 'in_city': False, 'geometry_version': net.get('geometry_version', 'route-network'),
                'next': [tuple(n) for n in seg.get('next', [])], 'route_only': True,
            }
    return out


class Store:
    """Thread-safe in-memory projection (no database); rebuilt by replaying topics on start."""

    def __init__(self, reference: dict | None = None, clock: Callable[[], float] = time.time):
        self._lock = threading.Lock()
        self.ref = reference if reference is not None else load_reference()
        self._clock = clock
        self.rqi: dict[tuple[str, str, str], dict] = {}
        self.pos: dict[tuple[str, str], dict] = {}
        self.jobs: dict[tuple[str, str], dict] = {}  # latest route_costs per (run, job)
        self.alert_ev: dict[tuple[str, str], dict] = {}  # latest alert per (run, alert_id)
        self.decisions_configured = False  # set when a decisions topic is consumed
        self.latest_event: dict[str, datetime] = {}  # run -> max event_time
        self.current_run: str | None = None
        self.last_message_at: float | None = None
        self.dropped = defaultdict(int)
        self.applied = defaultdict(int)
        self.connected = False
        self.source = 'kafka'  # 'replay' when loaded from a captured JSONL file

    # ---------------------------------------------------------------- ingest
    def apply(self, event: dict) -> bool:
        """Validate and upsert one event. Returns False when dropped."""
        kind = event.get('event_type')
        if kind not in ('rqi_segment', 'matched_position', 'route_costs', 'alert'):
            self.dropped['unexpected_event_type'] += 1
            return False
        try:
            validate(event, kind)
        except Exception:  # contract violations are counted, never fatal; payload is not logged
            self.dropped['invalid_' + kind] += 1
            return False
        run, when = event['sim_run_id'], _dt(event['event_time'])
        with self._lock:
            if kind == 'rqi_segment':
                key = (run, event['segment_id'], event['direction_id'])
                cur = self.rqi.get(key)
                if cur is not None and (event['revision'], event['event_time']) < (cur['revision'], cur['event_time']):
                    self.dropped['older_revision'] += 1
                    return False
                self.rqi[key] = event
            elif kind in ('route_costs', 'alert'):
                store, key = (self.jobs, (run, event['job_id'])) if kind == 'route_costs' else \
                    (self.alert_ev, (run, event['payload']['alert_id']))
                cur = store.get(key)
                if cur is not None and (event['revision'], event['event_time']) < (cur['revision'], cur['event_time']):
                    self.dropped['older_' + kind] += 1
                    return False
                store[key] = event
            else:
                key = (run, event['asset_id'])
                cur = self.pos.get(key)
                if cur is not None and event['event_time'] <= cur['event_time']:
                    self.dropped['older_position'] += 1
                    return False
                self.pos[key] = event
            if run not in self.latest_event or when > self.latest_event[run]:
                self.latest_event[run] = when
            self.current_run = max(self.latest_event, key=lambda r: self.latest_event[r])
            self.last_message_at = self._clock()
            self.applied[kind] += 1
        return True

    # ----------------------------------------------------------------- views
    def _now_dt(self) -> datetime | None:
        return self.latest_event.get(self.current_run) if self.current_run else None

    def meta(self) -> dict[str, Any]:
        with self._lock:
            now = self._now_dt()
            age = None if self.last_message_at is None else round(self._clock() - self.last_message_at, 1)
            return {
                'source': self.source, 'run_id': self.current_run or 'none',
                'map_version': next(iter(self.ref.values()))['geometry_version'] if self.ref else 'none',
                'scenario_now': _iso(now) if now else _iso(datetime.now(timezone.utc)),
                'mode': 'synthetic scenario', 'note': NOTE if self.source == 'kafka' else NOTE.replace('via Kafka', 'replayed from a file'),
                'has_data': now is not None,
                'capabilities': {'hazards': False, 'alerts': self._decisions(), 'routes': self._decisions(),
                                 'jobs': self._decisions(), 'health': False, 'idle': False,
                                 'truth': bool(load_truth()), 'pipeline': True},
                'kafka': {'connected': self.connected, 'last_message_age_s': age,
                          'applied': dict(self.applied), 'dropped': dict(self.dropped)},
            }

    def _rqi_view(self, seg_id: str, dir_id: str, now: datetime | None, run: str | None) -> dict[str, Any]:
        base = {'segment_id': seg_id, 'direction_id': dir_id, 'algo_version': None,
                'generated_at': _iso(now) if now else _iso(datetime.now(timezone.utc))}
        ev = self.rqi.get((run, seg_id, dir_id)) if run else None
        if ev is None:
            return {**base, 'rqi': None, 'class': 'unknown', 'confidence': None, 'freshness': 'unknown',
                    'last_evidence_at': None, 'expires_at': None, 'last_observed_class': None,
                    'last_observed_rqi': None, 'state_change': 'none',
                    'evidence': {'n_vehicles': 0, 'n_passes': 0, 'speed_drop_ratio': None, 'baseline_kmh': None,
                                 'density': None, 'vibration_confirmed': None},
                    'reason': 'No RQI record for this segment yet.'}
        p = ev['payload']
        ex = _dt(p.get('expires_at'))
        stale = ex is not None and now is not None and now > ex
        e = p['evidence']
        reasons = '; '.join(r.replace('_', ' ') for r in p.get('reasons', []))
        reason = reasons.capitalize() + '.' if reasons else 'Scored from fleet speed evidence.'
        if not stale and p.get('rqi') == 0:
            reason += ' ' + ALGO_NOTE_ZERO
        if stale:
            reason = 'Evidence expired. Last observed class is kept for reference; silence is not repair.'
        return {
            **base, 'algo_version': ev['algo_version'], 'parameter_version': ev['parameter_version'],
            'rqi': None if stale else p['rqi'], 'class': 'unknown' if stale else p['class'],
            'confidence': 0.0 if stale else p['confidence'],
            'freshness': 'stale' if stale else p['freshness'],
            'last_evidence_at': p['last_evidence_at'], 'expires_at': p['expires_at'],
            'last_observed_class': p.get('last_observed_class'), 'last_observed_rqi': p.get('last_observed_rqi'),
            'state_change': 'to_unknown' if stale else p['state_change'], 'reason': reason,
            'evidence': {'n_vehicles': e['n_vehicles'], 'n_passes': e['n_passes'],
                         'speed_drop_ratio': e.get('speed_drop_ratio'), 'baseline_kmh': e.get('baseline_kmh'),
                         'density': e.get('density_vehicles_per_km'), 'vibration_confirmed': None},
        }

    def segments(self) -> list[dict[str, Any]]:
        with self._lock:
            now, run = self._now_dt(), self.current_run
            out = []
            for s in self.ref.values():
                rq = self._rqi_view(s['segment_id'], s['direction_id'], now, run)
                if s.get('route_only') and rq['freshness'] == 'unknown':
                    rq['reason'] = 'Route-only road: no vehicle has driven it, so there is no road-quality evidence.'
                out.append({**{k: v for k, v in s.items() if k not in ('next', 'geometry_version')}, 'rqi': rq})
            return out

    def segment(self, segment_id: str) -> dict[str, Any] | None:
        return next((s for s in self.segments() if s['segment_id'] == segment_id), None)

    def vehicles(self) -> list[dict[str, Any]]:
        with self._lock:
            now, run = self._now_dt(), self.current_run
            out = []
            for (r, asset), ev in sorted(self.pos.items()):
                if r != run or now is None:
                    continue
                if (now - _dt(ev['event_time'])).total_seconds() > VEHICLE_TTL_S:
                    continue
                sp, p = ev['source_position'], ev['payload']
                matched = p.get('match_status') == 'matched'
                out.append({
                    'asset_id': asset, 'asset_class': ev['asset_class'],
                    'segment_id': p.get('segment_id') if matched else 'unmatched',
                    'direction_id': p.get('direction_id') if matched else 'unknown',
                    'along_segment_m': p.get('along_segment_m') or 0.0,
                    'latitude': sp['latitude'], 'longitude': sp['longitude'],
                    'heading_deg': sp.get('heading_deg') or 0.0, 'speed_kmh': round(sp['speed_kmh'], 1),
                    'match_quality': p.get('match_quality') or 0.0,
                    'status': 'unmatched' if not matched else ('moving' if sp['speed_kmh'] > 1 else 'stopped'),
                    'hazard_distance_m': None, 'event_time': ev['event_time'],
                })
            return out

    def _decisions(self) -> bool:
        return self.decisions_configured or bool(self.jobs) or bool(self.alert_ev)

    def decisions_enabled(self) -> bool:
        """True when route and SLA decisions are consumed (topic configured or events seen)."""
        return self._decisions()

    def jobs_view(self) -> list[dict[str, Any]]:
        """Latest delivery decision per job in the current run, worst SLA first."""
        with self._lock:
            run = self.current_run
            out = []
            for (r, job_id), ev in self.jobs.items():
                if r != run:
                    continue
                p = ev['payload']
                out.append({
                    **p['job'], 'asset_id': ev['asset_id'], 'projected_arrival': p['sla']['projected_arrival'],
                    'sla_status': p['sla']['status'], 'delay_estimate_s': p['sla']['delay_estimate_s'],
                    'sla_buffer_s': p['sla']['buffer_s'], 'suggestion': p['sla']['suggestion'],
                    'recommended_route_id': p['recommended_route_id'], 'reason_summary': p['reason_summary'],
                    'routes': p['routes'], 'generated_at': p['generated_at'], 'scoring_version': p['scoring_version'],
                    'freshness': p['freshness'],
                })
            rank = {'late': 0, 'at_risk': 1, 'on_track': 2, 'unknown': 3}
            return sorted(out, key=lambda j: (j['status'] == 'completed', rank[j['sla_status']], j['job_id']))

    def job(self, job_id: str) -> dict[str, Any] | None:
        return next((j for j in self.jobs_view() if j['job_id'] == job_id), None)

    def alerts(self) -> list[dict[str, Any]]:
        """Open delivery alerts of the current run; an alert not refreshed past expiry is marked stale."""
        with self._lock:
            run, now = self.current_run, self._now_dt()
            out = []
            for (r, _), ev in self.alert_ev.items():
                p = ev['payload']
                if r != run or p['status'] != 'open':
                    continue
                stale = now is not None and now > _dt(p['expires_at'])
                out.append({
                    'alert_id': p['alert_id'], 'alert_type': p['alert_type'], 'severity': p['severity'],
                    'asset_id': ev['asset_id'], 'timestamp': p['generated_at'], 'status': 'stale' if stale else 'open',
                    'hazard_episode_id': None, 'distance_to_hazard_m': None, 'direction_id': None, 'geometry_version': None,
                    'context': {'segment_id': None, 'geofence_id': None, 'job_id': p['context']['job_id'],
                                'delay_estimate_s': p['context']['delay_estimate_s']},
                    'message': p['message'], 'suggestion': p['suggestion'], 'last_evidence_at': p['last_evidence_at'],
                    'generated_at': p['generated_at'], 'expires_at': p['expires_at'],
                    'freshness': 'stale' if stale else p['freshness'],
                })
            rank = {'critical': 0, 'warning': 1, 'info': 2}
            return sorted(out, key=lambda a: (rank[a['severity']], a['alert_id']))

    def driver_job(self, vehicle: str) -> dict[str, Any] | None:
        return next((j for j in self.jobs_view() if j['asset_id'] == vehicle), None)

    def metrics(self) -> dict[str, Any]:
        segs = self.segments()
        return {
            'meta': self.meta(), 'vehicles_live': len(self.vehicles()),
            'poor_segments': sum(1 for s in segs if s['rqi']['class'] == 'poor' and s['rqi']['freshness'] == 'fresh'),
            'stale_segments': sum(1 for s in segs if s['rqi']['freshness'] == 'stale'),
            'unknown_segments': sum(1 for s in segs if s['rqi']['class'] == 'unknown'),
            'active_hazards': None,  # no hazard stage deployed
            'open_alerts': len(self.alerts()) if self._decisions() else None,
            'deliveries_at_risk': (sum(1 for j in self.jobs_view() if j['status'] == 'active' and j['sla_status'] != 'on_track')
                                   if self._decisions() else None),
            'maintenance_alerts': None, 'idle_vehicles': None,  # no health or idle stage deployed
        }

    def driver_me(self, vehicle: str) -> dict[str, Any] | None:
        vs = self.vehicles()
        v = next((x for x in vs if x['asset_id'] == vehicle), None)
        if v is None:
            return None
        route: list[dict[str, Any]] = []
        if v['segment_id'] != 'unmatched':
            with self._lock:
                now, run = self._now_dt(), self.current_run
                key, seen = (v['segment_id'], v['direction_id']), set()
                while key in self.ref and key not in seen:
                    seen.add(key)
                    s, rq = self.ref[key], self._rqi_view(*key, now, run)
                    route.append({'segment_id': key[0], 'length_m': round(s['length_m']),
                                  'class': rq['class'], 'freshness': rq['freshness']})
                    key = s['next'][0] if s['next'] else ('', '')
        return {'meta': self.meta(), 'vehicle': v, 'vehicles': [x['asset_id'] for x in vs], 'route': route}


class KafkaReader(threading.Thread):
    """Background consumer. Explicit assignment, no offset commits: the BFF rebuilds on start."""

    def __init__(self, store: Store, env: dict[str, str] | None = None,
                 consumer_factory: Callable[[dict], Any] | None = None):
        super().__init__(daemon=True, name='bff-kafka-reader')
        self.store, self.env = store, dict(os.environ if env is None else env)
        names = ('KAFKA_RQI_TOPIC', 'KAFKA_MATCHED_TOPIC', 'KAFKA_CONSUMER_GROUP')
        check_resources(self.env, names)  # prefix check; raises ConfigurationError with names only
        self.rqi_topic, self.matched_topic = self.env['KAFKA_RQI_TOPIC'], self.env['KAFKA_MATCHED_TOPIC']
        self.decisions_topic = self.env.get('KAFKA_DECISIONS_TOPIC') or None
        if self.decisions_topic:
            check_resources(self.env, ('KAFKA_DECISIONS_TOPIC',))
            store.decisions_configured = True
        self.config = {**connection_settings(self.env), 'group.id': self.env['KAFKA_CONSUMER_GROUP'],
                       'enable.auto.commit': False, 'auto.offset.reset': 'earliest'}
        self._factory = consumer_factory
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def _consumer(self):
        if self._factory:
            return self._factory(self.config)
        from confluent_kafka import Consumer
        return Consumer(self.config)

    def _assignment(self, consumer):
        from confluent_kafka import TopicPartition
        md = consumer.list_topics(timeout=10)
        parts = []
        wanted = [(self.rqi_topic, None), (self.matched_topic, MATCHED_TAIL)]
        if self.decisions_topic:
            wanted.append((self.decisions_topic, None))  # small: ranked routes and alerts, full retained history
        for topic, tail in wanted:
            t = md.topics.get(topic)
            if t is None or t.error is not None:
                raise RuntimeError('required_topic_unavailable')
            for pid in t.partitions:
                low, high = consumer.get_watermark_offsets(TopicPartition(topic, pid), timeout=10)
                start = low if tail is None else max(low, high - tail)
                parts.append(TopicPartition(topic, pid, start))
        return parts

    def run(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            consumer = None
            try:
                consumer = self._consumer()
                consumer.assign(self._assignment(consumer))
                self.store.connected, backoff = True, 1.0
                log.info('bff_kafka_assigned')
                while not self._stop.is_set():
                    msg = consumer.poll(1.0)
                    if msg is None:
                        continue
                    if msg.error():
                        log.warning('bff_kafka_message_error code=%s', error_label(msg.error()))
                        continue
                    try:
                        self.store.apply(json.loads(msg.value()))
                    except (ValueError, TypeError):
                        self.store.dropped['unparsable'] += 1
            except Exception as exc:  # reconnect with bounded backoff; never log values/credentials
                self.store.connected = False
                log.warning('bff_kafka_retry error=%s backoff_s=%.0f', type(exc).__name__, backoff)
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 30.0)
            finally:
                self.store.connected = False
                if consumer is not None:
                    try:
                        consumer.close()
                    except Exception:
                        pass


__all__ = ['Store', 'KafkaReader', 'ConfigurationError', 'load_reference']
