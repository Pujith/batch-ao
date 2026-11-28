"""Ordered, local-area directed polyline matching; no Kafka or road-quality truth.

State is scoped by run/asset/trip. This is a deterministic core for a future
Condense adapter; in-memory continuity is NOT a durable checkpoint mechanism.
"""
from collections import deque
from copy import deepcopy
from dataclasses import dataclass, asdict
from datetime import datetime
import hashlib
import math
from pyproj import CRS, Geod, Transformer
from core.contracts import validate


def angle_difference(a, b):
    return abs(((a - b + 180) % 360) - 180)


@dataclass(frozen=True)
class MatchConfig:
    parameter_version: str
    match_tolerance_m: float
    heading_tolerance_deg: float
    ambiguity_margin_m: float
    progress_slack_m: float
    boundary_m: float
    stopped_speed_kmh: float
    k_switch: int
    max_skip_hops: int
    max_gap_s: float
    max_speed_kmh: float
    max_projection_radius_m: float
    accuracy_max_m: float
    hdop_max: float
    satellites_min: int
    signal_quality_min: float

    def __post_init__(self):
        for key, value in asdict(self).items():
            if key == 'parameter_version':
                if not isinstance(value, str) or not value:
                    raise ValueError('parameter_version required')
            elif type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError('invalid matching parameter: ' + key)
        for key in ('k_switch', 'max_skip_hops', 'satellites_min'):
            if type(getattr(self, key)) is not int:
                raise ValueError('integer matching parameter required')
        if not (0 < self.heading_tolerance_deg < 90 and self.match_tolerance_m > 0
                and self.k_switch >= 1 and self.max_skip_hops >= 1 and self.max_gap_s > 0
                and self.max_speed_kmh > 0 and self.max_projection_radius_m > 0):
            raise ValueError('invalid matching bounds')


class DirectedMatcher:
    def __init__(self, references, config):
        self.config = config
        self.references = {}
        self.state = {}
        self.pending = {}
        self.last_seen = {}
        self.geod = Geod(ellps='WGS84')
        for event in references:
            validate(event, 'reference_segment')
            key = (event['segment_id'], event['direction_id'])
            if key in self.references:
                raise ValueError('duplicate directed reference')
            self.references[key] = deepcopy(event)
        if not self.references:
            raise ValueError('reference geometry is empty')
        first = next(iter(self.references.values()))['payload']['polyline'][0]
        self.origin = first
        crs = CRS.from_proj4(f'+proj=aeqd +lat_0={first[0]} +lon_0={first[1]} +datum=WGS84 +units=m')
        self.projection = Transformer.from_crs('EPSG:4326', crs, always_xy=True)
        self.lines = {}
        self.lengths = {}
        self.adjacency = {}
        for key, event in self.references.items():
            p = event['payload']
            points = [self.xy(lat, lon) for lat, lon in p['polyline']]
            legs, total = [], 0.0
            for a, b in zip(points, points[1:]):
                length = math.dist(a, b)
                if length < 1e-6:
                    raise ValueError('zero length polyline leg')
                tangent = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360
                legs.append((a, b, total, length, tangent))
                total += length
            if abs(total - p['length_km'] * 1000) > max(2, total * .01):
                raise ValueError('reference length disagrees with geometry')
            self.lines[key], self.lengths[key] = legs, total
            self.adjacency[key] = [(x['segment_id'], x['direction_id']) for x in p['next_segments']]
        for key, successors in self.adjacency.items():
            if len(successors) != len(set(successors)):
                raise ValueError('duplicate successor')
            for successor in successors:
                if successor not in self.references:
                    raise ValueError('missing successor reference')
                a, b = self.references[key]['payload'], self.references[successor]['payload']
                if a['to_node'] != b['from_node'] or math.dist(self.lines[key][-1][1], self.lines[successor][0][0]) > 2:
                    raise ValueError('disconnected successor endpoints')

    def xy(self, lat, lon):
        distance = self.geod.inv(self.origin[1], self.origin[0], lon, lat)[2]
        if distance > self.config.max_projection_radius_m:
            raise ValueError('outside configured local projection area')
        x, y = self.projection.transform(lon, lat, errcheck=True)
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError('projection failed')
        return x, y

    def paths(self, start, target):
        queue, found = deque([[start]]), []
        while queue:
            path = queue.popleft()
            if len(path) - 1 >= self.config.max_skip_hops:
                continue
            for nxt in self.adjacency[path[-1]]:
                if nxt in path:
                    continue
                new = path + [nxt]
                if nxt == target:
                    found.append(new)
                    if len(found) == 2:
                        return found  # Multiple routes mean skipped coverage is ambiguous.
                else:
                    queue.append(new)
        return found

    def project(self, key, point, heading):
        projections = []
        for a, b, offset, length, tangent in self.lines[key]:
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = max(0, min(1, ((point[0]-a[0])*dx + (point[1]-a[1])*dy) / length**2))
            distance = math.dist(point, (a[0]+t*dx, a[1]+t*dy))
            projections.append(dict(key=key, distance=distance, along=offset+t*length, tangent=tangent))
        nearest = min(x['distance'] for x in projections)
        # Check the tangent at the nearest projection, never pick a farther leg
        # merely because its bearing agrees (e.g. the other side of a hairpin).
        candidates = [x for x in projections if x['distance'] <= nearest + 1e-6
                      and (heading is None or angle_difference(heading, x['tangent']) <= self.config.heading_tolerance_deg)]
        if not candidates:
            return None
        if max(x['along'] for x in candidates) - min(x['along'] for x in candidates) > .01:
            return None  # Self-crossing geometry with unresolved progress.
        return min(candidates, key=lambda x: (x['distance'], -x['along']))

    def gps(self, payload):
        checks, reasons = [], []
        tests = {
            'gps_accuracy_m': lambda v: v <= self.config.accuracy_max_m,
            'hdop': lambda v: v <= self.config.hdop_max,
            'satellites_in_view': lambda v: v >= self.config.satellites_min,
            'signal_quality': lambda v: v >= self.config.signal_quality_min,
            'fix_type': lambda v: v in ('2d', '3d'),
        }
        for name, test in tests.items():
            if payload.get(name) is not None:
                checks.append(name)
                if not test(payload[name]):
                    reasons.append('gps_failed:' + name)
        status = 'known' if len(checks) == len(tests) else ('partial' if checks else 'unknown')
        if status != 'known':
            reasons.append('gps_evidence_' + status)
        return status, checks, reasons

    def match(self, event, processed_at):
        validate(event, 'normalized_position' if 'algo_version' in event else 'position')
        from core.events import check_time
        check_time(processed_at)
        c, p = self.config, event['payload']
        session = (event['sim_run_id'], event['asset_id'], event['trip_id'])
        now = datetime.fromisoformat(event['event_time'])
        status, checks, reasons = self.gps(p)
        output = {k: deepcopy(event[k]) for k in ('schema_version', 'sim_run_id', 'asset_id', 'trip_id', 'event_time', 'ingested_at', 'revision')}
        for name in ('timestamp', 'asset_type', 'asset_class', 'device_id'):
            if name in event:
                output[name] = event[name]
        output.update(event_type='matched_position', producer_id='road-qi-matcher', algo_version='directed-match-v1',
                      parameter_version=c.parameter_version, source_event_ids=[event['event_id']],
                      source_position=deepcopy(p), processed_at=processed_at)
        output['event_id'] = hashlib.sha256(f"{event['sim_run_id']}:{event['asset_id']}:{event['event_time']}:matched_position".encode()).hexdigest()
        result = dict(segment_id=None, direction_id=None, geometry_version=None, along_segment_m=None,
                      distance_to_road_m=None, local_tangent_deg=None, match_quality=0,
                      match_status='unmatched', gps_quality_status=status, gps_checks_performed=checks,
                      reasons=reasons, skipped_segments=[], gradient_pct=None,
                      gradient_reason='altitude_quality_not_established')
        output['payload'] = result

        def finish(reason):
            result['reasons'].append(reason)
            return validate(output, 'matched_position')

        if session in self.last_seen and now <= self.last_seen[session]:
            raise ValueError('duplicate_or_out_of_order; buffer/dedupe before matching')
        self.last_seen[session] = now
        previous = self.state.get(session)
        if previous and (now - previous['time']).total_seconds() > c.max_gap_s:
            self.state.pop(session, None)
            self.pending.pop(session, None)
            return finish('continuity_gap_reacquire_on_next_event')
        if any(x.startswith('gps_failed:') for x in reasons):
            self.pending.pop(session, None)
            return finish('gps_rejected')
        heading = p.get('heading_deg') if p['speed_kmh'] > c.stopped_speed_kmh else None
        if heading is None:
            reasons.append('heading_unreliable_or_missing')
            if previous is None:
                return finish('heading_and_continuity_unavailable')
        try:
            point = self.xy(p['latitude'], p['longitude'])
        except ValueError:
            self.pending.pop(session, None)
            return finish('outside_projection_area')
        candidates = []
        for key in self.references:
            candidate = self.project(key, point, heading)
            if candidate is None or candidate['distance'] > c.match_tolerance_m:
                continue
            candidate['path'] = [key]
            if previous:
                dt = (now - previous['time']).total_seconds()
                if key == previous['key']:
                    travelled = candidate['along'] - previous['along']
                    if travelled < -c.progress_slack_m:
                        continue
                else:
                    paths = self.paths(previous['key'], key)
                    if len(paths) != 1:
                        continue
                    candidate['path'] = paths[0]
                    travelled = self.lengths[previous['key']] - previous['along'] + sum(self.lengths[k] for k in paths[0][1:-1]) + candidate['along']
                if travelled > c.max_speed_kmh / 3.6 * dt + c.progress_slack_m:
                    continue
            candidates.append(candidate)
        if not candidates:
            self.pending.pop(session, None)
            return finish('no_plausible_directed_match')
        candidates.sort(key=lambda x: (x['distance'], x['key']))
        # Connected boundary tie: keep current until successor has observable progress.
        # This does not resolve unrelated parallel roads or vertically stacked roads.
        if previous:
            current = next((x for x in candidates if x['key'] == previous['key']), None)
            if current and current['along'] >= self.lengths[current['key']] - c.boundary_m:
                successors = [x for x in candidates if len(x['path']) > 1 and x['along'] > c.boundary_m]
                if successors:
                    candidates = [x for x in candidates if x != current]
                elif all(x['key'] == previous['key'] or len(x['path']) > 1 and x['along'] <= c.boundary_m for x in candidates):
                    candidates = [current]
        best = candidates[0]
        rivals = [x for x in candidates[1:] if x['distance'] - best['distance'] <= c.ambiguity_margin_m]
        if rivals:
            self.pending.pop(session, None)
            return finish('ambiguous_geometry')
        if previous and best['key'] != previous['key']:
            target, count = self.pending.get(session, (None, 0))
            count = count + 1 if target == best['key'] else 1
            self.pending[session] = (best['key'], count)
            if count < c.k_switch:
                return finish('switch_pending')
        self.pending.pop(session, None)
        quality = max(0, 1 - best['distance'] / c.match_tolerance_m)
        quality *= {'known':1.0, 'partial':.75, 'unknown':.5}[status]
        if heading is None:
            quality *= .5
        key = best['key']
        result.update(segment_id=key[0], direction_id=key[1], geometry_version=self.references[key]['payload']['geometry_version'],
                      along_segment_m=best['along'], distance_to_road_m=best['distance'], local_tangent_deg=best['tangent'],
                      match_quality=quality, match_status='matched',
                      skipped_segments=[dict(segment_id=k[0], direction_id=k[1], coverage='unknown') for k in best['path'][1:-1]])
        self.state[session] = dict(key=key, along=best['along'], time=now)
        return finish('unique_directed_match')

    def reset_run(self, run_id):
        for state in (self.state, self.pending, self.last_seen):
            for key in list(state):
                if key[0] == run_id:
                    del state[key]
