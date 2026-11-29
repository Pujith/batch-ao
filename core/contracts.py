"""Draft 2020-12 validation plus invariants JSON Schema cannot express.

Schemas are authoritative; this module adds finite numbers, UTC and entity/time
consistency. No network schema resolution is used.
"""
from datetime import datetime
from functools import lru_cache
from importlib.resources import files
import json
import math
from jsonschema import Draft202012Validator, FormatChecker, ValidationError

KINDS = {'position', 'normalized_position', 'reference_segment', 'matched_position',
         'sim_control', 'segment_traffic', 'pass_observation', 'rqi_segment'}


@lru_cache(maxsize=None)
def validator(kind):
    if kind not in KINDS:
        raise ValueError('unsupported contract')
    schema = json.loads(files('schemas').joinpath(kind + '.json').read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def finite_tree(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('non-finite number')
    if isinstance(value, dict):
        for child in value.values():
            finite_tree(child)
    if isinstance(value, (list, tuple)):
        for child in value:
            finite_tree(child)


def validate(event, kind):
    finite_tree(event)
    try:
        validator(kind).validate(event)
    except ValidationError as exc:
        # Field path only: avoid credentials/payload values in runtime errors.
        raise ValueError('invalid ' + kind + ' at ' + '.'.join(map(str, exc.absolute_path))) from None
    if 'timestamp' in event and event['timestamp'] != event['event_time']:
        raise ValueError('timestamp/event_time mismatch')
    p = event['payload']
    if kind == 'normalized_position' and not math.isclose(p['speed_mps'], p['speed_kmh'] / 3.6, abs_tol=1e-9):
        raise ValueError('inconsistent speed units')
    if kind == 'pass_observation':
        if event['asset_id'] != p['asset_id'] or event['trip_id'] != p['trip_id']:
            raise ValueError('pass entity mismatch')
        if p['enter_time'] > p['exit_time'] or p['exit_time'] != event['event_time']:
            raise ValueError('invalid pass interval')
        if p['reference_valid'] != (p['journey_reference_speed_kmh'] is not None and p['journey_reference_speed_kmh'] > 0):
            raise ValueError('invalid pass reference validity')
    if kind == 'rqi_segment':
        if p['class'] == 'unknown' and p['rqi'] is not None:
            raise ValueError('unknown RQI must be null')
        if p['freshness'] == 'stale' and (p['class'] != 'unknown' or p['rqi'] is not None):
            raise ValueError('stale RQI must be unknown')
    if kind == 'reference_segment':
        if p['from_node'] == p['to_node']:
            raise ValueError('segment must have distinct directed endpoints')
        if len({tuple(x) for x in p['polyline']}) < 2:
            raise ValueError('degenerate polyline')
        if p['length_km'] <= 0:
            raise ValueError('positive segment length required')
    if kind == 'sim_control' and p['scenario_now'] != event['event_time']:
        raise ValueError('control event_time must equal scenario_now')
    if kind == 'segment_traffic':
        start, end = (datetime.fromisoformat(p[k]) for k in ('interval_start', 'interval_end'))
        if start >= end or p['interval_end'] != event['event_time']:
            raise ValueError('invalid traffic interval')
        if p['density_vehicles_per_km'] is None and not p['density_reason']:
            raise ValueError('missing density reason')
    return event


class ClockGuard:
    """Per-run ordered control guard; restore/checkpoint outside this pure helper."""
    def __init__(self):
        self.state = {}

    def accept(self, event):
        validate(event, 'sim_control')
        p = event['payload']
        now = datetime.fromisoformat(p['scenario_now'])
        previous = self.state.get(event['sim_run_id'])
        if previous and (p['sequence'] <= previous[0] or now < previous[1]):
            raise ValueError('non-monotonic control event; reset requires a new run ID')
        self.state[event['sim_run_id']] = (p['sequence'], now)
        return event
