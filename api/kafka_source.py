"""Kafka-backed data source for the BFF.

Consumes only processed Condense outputs and serves views of them. It never computes road
quality, hazards or routes (that stays in Condense), and never exposes Kafka credentials.

Inputs
  * `rqi_segment` events  (KAFKA_RQI_TOPIC)      -> latest revision per (run, segment, direction)
  * `matched_position`    (KAFKA_MATCHED_TOPIC)  -> latest position per (run, asset)
  * truth-free reference geometry from config/reference-segments.dev.json (bundled map)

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


def load_reference(path: Path = REFERENCE_PATH) -> dict[tuple[str, str], dict[str, Any]]:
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
    return out


class Store:
    """Thread-safe in-memory projection (no database); rebuilt by replaying topics on start."""

    def __init__(self, reference: dict | None = None, clock: Callable[[], float] = time.time):
        self._lock = threading.Lock()
        self.ref = reference if reference is not None else load_reference()
        self._clock = clock
        self.rqi: dict[tuple[str, str, str], dict] = {}
        self.pos: dict[tuple[str, str], dict] = {}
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
        if kind not in ('rqi_segment', 'matched_position'):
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
                'capabilities': {'hazards': False, 'alerts': False, 'routes': False, 'jobs': False, 'health': False,
                                 'idle': False, 'truth': bool(load_truth()), 'pipeline': True},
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
            return [{**{k: v for k, v in s.items() if k not in ('next', 'geometry_version')},
                     'rqi': self._rqi_view(s['segment_id'], s['direction_id'], now, run)}
                    for s in self.ref.values()]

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

    def metrics(self) -> dict[str, Any]:
        segs = self.segments()
        return {
            'meta': self.meta(), 'vehicles_live': len(self.vehicles()),
            'poor_segments': sum(1 for s in segs if s['rqi']['class'] == 'poor' and s['rqi']['freshness'] == 'fresh'),
            'stale_segments': sum(1 for s in segs if s['rqi']['freshness'] == 'stale'),
            'unknown_segments': sum(1 for s in segs if s['rqi']['class'] == 'unknown'),
            'active_hazards': None, 'open_alerts': None,  # no hazard/alert stage deployed
            'deliveries_at_risk': None, 'maintenance_alerts': None, 'idle_vehicles': None,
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
        for topic, tail in ((self.rqi_topic, None), (self.matched_topic, MATCHED_TAIL)):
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
