"""Route cost and delivery SLA risk (spec 5.4 and 5.6). Pure and deterministic; no Kafka, no clocks.

Inputs (all validated by core.contracts):
  rqi_segment      latest revision per (run, segment, direction): observed moving speed and road class
  matched_position latest position per (run, asset): where the vehicle is and how fast it moves
  delivery_job     latest revision per (run, job): window, stops and candidate routes (ordered directed segments)

Outputs: route_costs (ranked candidate routes with unit-labelled values and assumptions) and sla alerts
on status changes. Rules followed from the build specification:
  * Only the remaining part of the current segment and downstream segments count.
  * Expected speed prefers a live moving estimate for the current segment, then fresh observed moving
    speed (baseline * speed_drop_ratio), then a positive configured free-flow prior that is flagged as an
    assumption. An observed speed is never multiplied by a second quality factor.
  * Zero live speed is a stopped state, never a divisor: a positive fallback is used and flagged.
  * Unknown road quality adds unknown distance, never a good-road score; stale evidence counts as unknown.
  * Revisions derive from the scenario clock, so a replay of the same inputs reproduces the same IDs.
Parameters are PROPOSED development values (config/routing.dev.json), not validated thresholds.
"""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import math

from core.contracts import validate
from core.events import utc_text

ALGO = 'route-sla-v1'
CLASSES = ('good', 'degraded', 'poor')
ORDER = ['good', 'degraded', 'unknown', 'poor']


def dt(text):
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def _pos(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def check_config(c):
    """Fail fast on missing or non-positive parameters; production profile is all null."""
    if not c.get('parameter_version'):
        raise ValueError('routing_parameters_not_ratified')
    flat = [c[k] for k in ('eval_interval_s', 'max_position_age_s', 'min_live_speed_kmh', 'arrival_distance_m', 'sla_buffer_s')]
    for group in ('free_flow_prior_kmh', 'fuel_rate_lph', 'idle_rate_lph', 'urgency_multiplier', 'cargo_sensitivity_multiplier'):
        flat += list(c[group].values())
    flat += list(c['scales'].values()) + [c['weights'][k] for k in ('eta', 'fuel', 'wear', 'rqi', 'sla')]
    flat += [c['wear_per_km'][k] for k in CLASSES]
    if not all(_pos(v) for v in flat):
        raise ValueError('routing_parameters_invalid')
    if not all(isinstance(c['roughness'][k], (int, float)) and c['roughness'][k] >= 0 for k in CLASSES):
        raise ValueError('routing_parameters_invalid')
    return c


def _hav_m(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371000.0 * math.asin(math.sqrt(h))


def polyline_length_m(poly):
    return sum(_hav_m(poly[i], poly[i + 1]) for i in range(len(poly) - 1))


def lengths_from(references, network):
    """{(segment_id, direction_id): metres} from reference envelopes plus route-only network roads."""
    out = {(r['segment_id'], r['direction_id']): polyline_length_m(r['payload']['polyline']) for r in references}
    for s in network.get('segments', []):
        out[(s['segment_id'], s['direction_id'])] = polyline_length_m(s['polyline'])
    return out


def build_job_event(template, routes, run_id, asset_id, trip_id, departure, event_time, now,
                    revision=1, status='active'):
    """A valid delivery_job envelope from a hardcoded job template. Window ends count from `departure`
    (the vehicle's first matched position of the run), so the same inputs always give the same job."""
    end = departure + timedelta(seconds=template['window_end_offset_s'])
    event = {
        'schema_version': '1.0', 'event_type': 'delivery_job', 'event_id': _id(run_id, 'job', template['job_id'], revision),
        'sim_run_id': run_id, 'producer_id': 'road-qi-decisions-config', 'event_time': event_time, 'ingested_at': now,
        'processed_at': now, 'revision': revision, 'asset_id': asset_id, 'trip_id': trip_id,
        'payload': {
            'job_id': template['job_id'], 'driver_id': template['driver_id'], 'delivery_priority': template['delivery_priority'],
            'cargo_sensitivity': template['cargo_sensitivity'], 'status': status,
            'current_stop_sequence': template['current_stop_sequence'], 'total_stops': template['total_stops'],
            'remaining_dwell_before_target_s': template['remaining_dwell_before_target_s'],
            'delivery_window_start': utc_text(end - timedelta(hours=1)), 'delivery_window_end': utc_text(end),
            'planned_route_id': template['planned_route_id'],
            'candidate_routes': [{'route_id': r['route_id'], 'segments': [{'segment_id': a, 'direction_id': b} for a, b in r['segments']]}
                                 for r in routes]}}
    return validate(event, 'delivery_job')


def _id(*parts):
    return hashlib.sha256(':'.join(str(p) for p in parts).encode()).hexdigest()


class RoutePlanner:
    def __init__(self, lengths, params, jobs_config=None):
        self.lengths = lengths
        self.p = check_config(params)
        self.jobs_config = jobs_config  # hardcoded job templates; None means jobs arrive only as delivery_job events
        self.rqi, self.pos, self.jobs = {}, {}, {}
        self.clock = {}
        self.route_changes = {}
        self.last_eval, self.last_rev, self.alerted, self.done, self.dirty = {}, {}, {}, set(), set()
        self.counts = Counter()

    # ------------------------------------------------------------------ ingest
    def handle(self, event, now, emit=True):
        """Apply one input; returns output events (empty while rebuilding state, emit=False)."""
        kind = event.get('event_type')
        if kind not in ('rqi_segment', 'matched_position', 'delivery_job'):
            raise ValueError('unsupported_decision_input')
        validate(event, kind)
        run, when = event['sim_run_id'], dt(event['event_time'])
        trigger = None
        if kind == 'rqi_segment':
            key = (run, event['segment_id'], event['direction_id'])
            cur = self.rqi.get(key)
            if cur is not None and (event['revision'], event['event_time']) < (cur['revision'], cur['event_time']):
                self.counts['older_rqi'] += 1
                return []
            self.rqi[key] = event
            trigger = 'rqi'
            for jk, job in self.jobs.items():
                if jk[0] == run and any((event['segment_id'], event['direction_id']) in self._refs(r)
                                        for r in job['payload']['candidate_routes']):
                    self.dirty.add(jk)
        elif kind == 'delivery_job':
            key = (run, event['payload']['job_id'])
            cur = self.jobs.get(key)
            if cur is not None and (event['revision'], event['event_time']) < (cur['revision'], cur['event_time']):
                self.counts['older_job'] += 1
                return []
            self.jobs[key] = event
            self.dirty.add(key)
            if event['payload']['status'] == 'completed':
                return self._finish(key, event, when, now) if emit else []
            trigger = 'job'
        else:
            p = event['payload']
            if p.get('match_status') != 'matched':
                self.counts['unmatched_position'] += 1
                return []
            key = (run, event['asset_id'])
            cur = self.pos.get(key)
            if cur is not None and event['event_time'] <= cur['event_time']:
                self.counts['older_position'] += 1
                return []
            self.pos[key] = event
            self._install_jobs(run, event, now)
            trigger = 'position'
        # RQI can arrive ahead of positions on the other topic. It supplies
        # evidence, while accepted vehicle/job events advance the decision clock.
        if kind != 'rqi_segment' and (run not in self.clock or when > self.clock[run]):
            self.clock[run] = when
        if not emit or trigger is None:
            return []
        clock = when if trigger in ('position', 'job') else self.clock.get(run, when)
        out = []
        asset = event['asset_id'] if kind != 'rqi_segment' else None
        for jk, job in sorted(self.jobs.items()):
            if jk[0] != run or jk in self.done or job['payload']['status'] != 'active':
                continue
            if asset is not None and job['asset_id'] != asset:
                continue
            if trigger == 'position':
                current = (event['payload']['segment_id'], event['payload']['direction_id'])
                candidates = job['payload']['candidate_routes']
                planned = next(r for r in candidates if r['route_id'] == job['payload']['planned_route_id'])
                eligible = [r for r in candidates if current in self._refs(r)]
                if current not in self._refs(planned) and len(eligible) == 1:
                    job = deepcopy(job)
                    previous = job['payload']['planned_route_id']
                    job['payload']['planned_route_id'] = eligible[0]['route_id']
                    self.jobs[jk] = job
                    self.route_changes[jk] = (previous, eligible[0]['route_id'])
                    self.dirty.add(jk)
            if trigger == 'position':  # arrival is checked on every position, not only when an evaluation is due
                finished = self._arrival(jk, job, now)
                if finished is not None:
                    out.extend(finished)
                    continue
            last = self.last_eval.get(jk)
            due = trigger == 'job' or jk in self.dirty or last is None or (clock - last).total_seconds() >= self.p['eval_interval_s']
            if due:
                out.extend(self._evaluate(jk, job, clock, now))
        return out

    def _install_jobs(self, run, position, now):
        """Hardcoded jobs start with the vehicle's first matched position of a run (no job topic needed)."""
        if not self.jobs_config:
            return
        for tpl in self.jobs_config['jobs']:
            key = (run, tpl['job_id'])
            if tpl['asset_id'] == position['asset_id'] and key not in self.jobs:
                self.jobs[key] = build_job_event(tpl, self.jobs_config['routes'], run, tpl['asset_id'], position['trip_id'],
                                                 dt(position['event_time']), position['event_time'], now)
                self.dirty.add(key)
                self.counts['jobs_installed'] += 1

    # --------------------------------------------------------------- evaluation
    @staticmethod
    def _refs(route):
        return [(s['segment_id'], s['direction_id']) for s in route['segments']]

    def _observed(self, run, sid, did, now):
        """(speed, class, confidence, evidence_time, expires) from a FRESH rqi record, else None."""
        ev = self.rqi.get((run, sid, did))
        if ev is None or dt(ev['event_time']) > now:
            return None
        pay = ev['payload']
        expires = dt(pay['expires_at']) if pay.get('expires_at') else None
        if pay['freshness'] != 'fresh' or (expires is not None and now > expires):
            return None
        e = pay['evidence']
        speed = None
        if _pos(e.get('baseline_kmh')) and _pos(e.get('speed_drop_ratio')):
            speed = e['baseline_kmh'] * e['speed_drop_ratio']
        return speed, pay['class'], pay.get('confidence'), pay.get('last_evidence_at'), pay.get('expires_at')

    def _route(self, run, route, cur, pos_ev, job, now, window_end):
        p, jp = self.p, job['payload']
        refs = self._refs(route)
        seg, did = cur
        start = refs.index((seg, did))
        along = pos_ev['payload'].get('along_segment_m') or 0.0
        live = pos_ev['source_position']['speed_kmh']
        cls = pos_ev['asset_class']
        legs, assumptions = [], []
        eta = fuel = wear = pen = poor = unknown = km_total = 0.0
        classes, confs, ev_times, exp_times = [], [], [], []
        for k, (sid, d) in enumerate(refs[start:]):
            length = self.lengths.get((sid, d))
            if length is None:
                raise ValueError('unknown_segment_length')
            km = max(length - (along if k == 0 else 0.0), 0.0) / 1000
            obs = self._observed(run, sid, d, now)
            speed = source = None
            if k == 0 and live >= p['min_live_speed_kmh']:
                speed, source = live, 'live_vehicle_speed'
            elif k == 0:
                assumptions.append('vehicle is stopped; fallback speed used for the current segment')
            if speed is None and obs and obs[0]:
                speed, source = obs[0], 'observed_moving_speed'
            if speed is None:
                speed, source = p['free_flow_prior_kmh'][cls], 'free_flow_prior'
                if 'free-flow prior speed used where no fresh observed speed exists' not in assumptions:
                    assumptions.append('free-flow prior speed used where no fresh observed speed exists')
            road = obs[1] if obs and obs[1] in CLASSES else 'unknown'
            t_s = 3600 * km / speed
            eta += t_s
            fuel += p['fuel_rate_lph'][cls] * t_s / 3600
            if road in CLASSES:
                wear += km * p['wear_per_km'][road]
                pen += km * p['roughness'][road]
                poor += km if road == 'poor' else 0.0
            else:
                unknown += km
            if obs and obs[2] is not None:
                confs.append(obs[2])
            if obs and obs[3]:
                ev_times.append(obs[3])
            if obs and obs[4]:
                exp_times.append(obs[4])
            classes.append(road)
            km_total += km
            legs.append({'segment_id': sid, 'direction_id': d, 'length_m': round(km * 1000, 1), 'class': road,
                         'expected_speed_kmh': round(speed, 2), 'speed_source': source})
        dwell = jp['remaining_dwell_before_target_s']
        eta += dwell
        fuel += p['idle_rate_lph'][cls] * dwell / 3600
        arrival = now + timedelta(seconds=eta)
        sla = self._sla(arrival, window_end)
        urgency, cargo = p['urgency_multiplier'][jp['delivery_priority']], p['cargo_sensitivity_multiplier'][jp['cargo_sensitivity']]
        w, sc = p['weights'], p['scales']
        comp = {'eta': w['eta'] * (eta / sc['eta_s']) * urgency, 'fuel': w['fuel'] * (fuel / sc['fuel_l']),
                'wear': w['wear'] * (wear / sc['wear']), 'road_quality': w['rqi'] * (pen / sc['road_km']) * cargo,
                'sla': w['sla'] * {'late': 1.0, 'at_risk': 0.5}.get(sla, 0.0) * urgency}
        if unknown > 0:
            assumptions.append('unknown road quality: no wear or road penalty counted for that distance')
        return {
            'route_id': route['route_id'], 'legs': legs, 'distance_km': round(km_total, 3), 'eta_s': round(eta, 1),
            'eta_min': round(eta / 60, 1), 'projected_arrival': utc_text(arrival), 'sla_status': sla,
            'fuel_est_l': round(fuel, 3), 'wear_est': round(wear, 4), 'wear_unit': p['wear_unit'],
            'wear_cost_currency': None, 'currency_code': None, 'road_penalty_km': round(pen, 3), 'poor_km': round(poor, 3),
            'unknown_distance_km': round(unknown, 3), 'min_segment_class': max(classes, key=ORDER.index),
            'confidence': round(min(confs), 3) if confs else None,
            'confidence_reason': 'lowest_fresh_rqi_confidence_on_route' if confs else 'no_fresh_road_quality_evidence',
            'normalized_cost_components': {k: round(v, 5) for k, v in comp.items()}, 'total_cost': round(sum(comp.values()), 5),
            'assumptions': assumptions, 'last_evidence_at': min(ev_times) if ev_times else None,
            'expires_at': min(exp_times) if exp_times else None, 'freshness': 'fresh' if ev_times else 'unknown',
        }

    def _sla(self, arrival, window_end):
        if arrival > window_end:
            return 'late'
        if arrival > window_end - timedelta(seconds=self.p['sla_buffer_s']):
            return 'at_risk'
        return 'on_track'

    def _evaluate(self, jk, job, clock, now):
        run = jk[0]
        pos_ev = self.pos.get((run, job['asset_id']))
        if pos_ev is None or (clock - dt(pos_ev['event_time'])).total_seconds() > self.p['max_position_age_s']:
            self.counts['no_current_position'] += 1
            return []
        jp = job['payload']
        pp = pos_ev['payload']
        cur = (pp['segment_id'], pp['direction_id'])
        window_end = dt(jp['delivery_window_end'])
        routes, bad = [], 0
        for r in jp['candidate_routes']:
            if cur in self._refs(r):
                try:
                    routes.append(self._route(run, r, cur, pos_ev, job, clock, window_end))
                except ValueError:
                    bad += 1
        self.counts['routes_dropped_unknown_length'] += bad
        routes.sort(key=lambda r: (r['total_cost'], r['route_id'] != jp['planned_route_id'], r['route_id']))
        self.last_eval[jk] = clock
        self.dirty.discard(jk)
        rev = self._revision(jk, clock)
        return [self._route_event(jk, job, pos_ev, routes, clock, now, rev, window_end)] + self._alerts(jk, job, routes, clock, now, rev)

    def _arrival(self, jk, job, now):
        """Last segment of the planned route, within the arrival distance, ends the job (None if not arrived)."""
        pos_ev = self.pos.get((jk[0], job['asset_id']))
        if pos_ev is None:
            return None
        jp, pp = job['payload'], pos_ev['payload']
        planned = next(r for r in jp['candidate_routes'] if r['route_id'] == jp['planned_route_id'])
        last_ref = self._refs(planned)[-1]
        length = self.lengths.get(last_ref)
        if (pp['segment_id'], pp['direction_id']) == last_ref and length is not None \
                and length - (pp.get('along_segment_m') or 0) <= self.p['arrival_distance_m']:
            return self._finish(jk, job, dt(pos_ev['event_time']), now, arrived=True)
        return None

    def _revision(self, jk, clock):
        rev = int(clock.timestamp() * 1000)
        rev = max(rev, self.last_rev.get(jk, 0) + 1)
        self.last_rev[jk] = rev
        return rev

    # ------------------------------------------------------------------ outputs
    def _reason(self, routes, planned_id):
        if not routes:
            return None, 'The vehicle is not on any candidate route (off route or not matched to one).'
        best = routes[0]
        if len(routes) == 1:
            return best['route_id'], 'Only one candidate route contains the vehicle\'s current segment.'
        planned = next((r for r in routes if r['route_id'] == planned_id), None)
        if planned is None or best['route_id'] == planned_id:
            return best['route_id'], 'The planned route has the lowest cost.'
        dt_min = (planned['eta_s'] - best['eta_s']) / 60
        parts = [f"{best['route_id']} is {abs(dt_min):.1f} min {'faster' if dt_min >= 0 else 'slower'} than planned {planned_id}"]
        if planned['poor_km'] - best['poor_km'] > 0:
            parts.append(f"with {planned['poor_km'] - best['poor_km']:.1f} km less poor road")
        text = ' '.join(parts) + '.'
        if best['unknown_distance_km'] > 0:
            text += f" It includes {best['unknown_distance_km']:.1f} km of unknown road costed with a free-flow prior (low confidence)."
        return best['route_id'], text

    def _route_event(self, jk, job, pos_ev, routes, clock, now, rev, window_end, completed=False):
        jp, pp = job['payload'], pos_ev['payload']
        rec_id, reason = self._reason(routes, jp['planned_route_id'])
        sla_route = next((r for r in routes if r['route_id'] == jp['planned_route_id']), routes[0] if routes else None)
        status = sla_route['sla_status'] if sla_route else 'unknown'
        arrival = dt(sla_route['projected_arrival']) if sla_route else None
        delay = max(0.0, (arrival - window_end).total_seconds()) if arrival else 0.0
        suggestion = None
        best = routes[0] if routes else None
        if status in ('at_risk', 'late'):
            if best and best['route_id'] != sla_route['route_id'] and ORDER_SLA[best['sla_status']] < ORDER_SLA[status]:
                suggestion = f"Switch to {best['route_id']}: arrival {best['sla_status'].replace('_', ' ')}. {reason}"
            else:
                suggestion = 'No better route from here. Inform the customer; reordering stops is not built yet.'
        freshness = 'fresh' if any(r['freshness'] == 'fresh' for r in routes) else 'unknown'
        if completed:  # outcome of the delivery: arrival (the scenario clock now) against the window end
            delay = max(0.0, (clock - window_end).total_seconds())
            status, suggestion, arrival = ('late' if delay > 0 else 'on_track'), None, clock
            rec_id, reason, sla_route = None, 'Job arrived; no further route evaluation.', None
        if jk in self.route_changes:
            previous, selected = self.route_changes[jk]
            reason = f'Route changed from {previous} to {selected}, confirmed by vehicle movement. ' + reason
        payload = {
            'job': {**{k: jp[k] for k in ('job_id', 'driver_id', 'delivery_priority', 'cargo_sensitivity', 'current_stop_sequence',
                                          'total_stops', 'delivery_window_start', 'delivery_window_end', 'planned_route_id')},
                    'status': 'completed' if completed else 'active'},
            'current': {'segment_id': pp['segment_id'], 'direction_id': pp['direction_id'],
                        'along_segment_m': pp.get('along_segment_m') or 0.0, 'speed_kmh': pos_ev['source_position']['speed_kmh']},
            'scenario_now': utc_text(clock), 'generated_at': utc_text(clock), 'recommended_route_id': rec_id,
            'reason_summary': reason, 'routes': routes,
            'sla': {'status': status, 'route_id': sla_route['route_id'] if sla_route else None, 'delay_estimate_s': round(delay),
                    'projected_arrival': utc_text(arrival) if arrival else None,
                    'window_end': jp['delivery_window_end'], 'buffer_s': self.p['sla_buffer_s'], 'suggestion': suggestion},
            'scoring_version': ALGO, 'parameter_version': self.p['parameter_version'], 'freshness': freshness,
        }
        return self._envelope('route_costs', jk, job, clock, now, rev, payload)

    def _alerts(self, jk, job, routes, clock, now, rev):
        jp = job['payload']
        sla_route = next((r for r in routes if r['route_id'] == jp['planned_route_id']), routes[0] if routes else None)
        status = sla_route['sla_status'] if sla_route else 'unknown'
        last = self.alerted.get(jk)
        if status in ('at_risk', 'late') and status != last:
            self.alerted[jk] = status
            return [self._alert(jk, job, sla_route, status, 'open', clock, now, rev)]
        if status == 'on_track' and last in ('at_risk', 'late'):
            self.alerted[jk] = 'on_track'
            return [self._alert(jk, job, sla_route, status, 'cleared', clock, now, rev)]
        return []

    def _alert(self, jk, job, route, status, state, clock, now, rev, note=None):
        jp = job['payload']
        window_end = dt(jp['delivery_window_end'])
        arrival = dt(route['projected_arrival']) if route else None
        delay = max(0.0, (arrival - window_end).total_seconds()) if arrival else 0.0
        if note:
            msg = note
        elif state == 'cleared':
            msg = f"{jp['job_id']} is back on track"
        elif status == 'late':
            msg = f"{jp['job_id']} will miss its window by {delay / 60:.1f} min"
        else:
            msg = f"{jp['job_id']} is at risk: projected arrival is within {self.p['sla_buffer_s'] / 60:.0f} min of the window end"
        payload = {
            'alert_id': _id(jk[0], jk[1], 'sla'), 'alert_type': 'sla_risk',
            'severity': 'critical' if status == 'late' else 'warning' if status == 'at_risk' else 'info', 'status': state,
            'message': msg, 'suggestion': None,
            'context': {'job_id': jp['job_id'], 'route_id': route['route_id'] if route else None, 'delay_estimate_s': round(delay),
                        'projected_arrival': route['projected_arrival'] if route else None, 'window_end': jp['delivery_window_end']},
            'last_evidence_at': utc_text(clock), 'generated_at': utc_text(clock),
            'expires_at': utc_text(clock + timedelta(minutes=10)), 'freshness': 'fresh',
        }
        return self._envelope('alert', jk, job, clock, now, rev, payload)

    def _finish(self, jk, job, clock, now, arrived=False):
        """Job completed or vehicle arrived: stop evaluating, close any open alert. Idempotent."""
        if jk in self.done:
            return []
        self.done.add(jk)
        out = []
        pos_ev = self.pos.get((jk[0], job['asset_id']))
        if pos_ev is not None:
            rev = self._revision(jk, clock)
            out.append(self._route_event(jk, job, pos_ev, [], clock, now, rev, dt(job['payload']['delivery_window_end']), completed=True))
        if self.alerted.get(jk) in ('at_risk', 'late'):
            self.alerted[jk] = 'on_track'
            rev = self._revision(jk, clock)
            note = f"{job['payload']['job_id']} {'arrived' if arrived else 'completed'}; delivery alert closed"
            out.append(self._alert(jk, job, None, 'on_track', 'cleared', clock, now, rev, note=note))
        return out

    def _envelope(self, kind, jk, job, clock, now, rev, payload):
        event = {'schema_version': '1.0', 'event_id': _id(jk[0], kind, jk[1], rev), 'event_type': kind, 'sim_run_id': jk[0],
                 'producer_id': 'road-qi-decisions', 'event_time': utc_text(clock), 'ingested_at': now, 'processed_at': now,
                 'revision': rev, 'asset_id': job['asset_id'], 'job_id': jk[1], 'algo_version': ALGO, 'payload': payload}
        validate(event, kind)
        self.counts['published_' + kind] += 1
        return event


ORDER_SLA = {'on_track': 0, 'at_risk': 1, 'late': 2, 'unknown': 3}
