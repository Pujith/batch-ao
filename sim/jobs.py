"""Synthetic delivery_job events for the simulator. No road quality or truth is carried.

A job states what the dispatcher knows: who drives, the stops, the delivery window and the candidate
routes as ordered directed segments. The decision stage works out the rest from observed data.
Heartbeat revisions keep job state inside topic retention so a restarted stage can rebuild it.
"""
from datetime import datetime, timedelta
from importlib.resources import files
import hashlib
import json

from core.contracts import validate
from core.events import utc_text


def load_jobs(path=None):
    text = path.read_text() if path else files('sim').joinpath('scenarios/jobs.json').read_text()
    return json.loads(text)


def job_event(cfg, job, run_id, start, event_time, now, revision, status='active'):
    """One delivery_job envelope. Window offsets are seconds after the run start (scenario time)."""
    end = start + timedelta(seconds=job['window_end_offset_s'])
    event = dict(
        schema_version='1.0', event_type='delivery_job',
        event_id=hashlib.sha256(f"{run_id}:job:{job['job_id']}:{revision}".encode()).hexdigest(),
        sim_run_id=run_id, producer_id='configure26-simulator', event_time=utc_text(event_time),
        ingested_at=now, processed_at=now, revision=revision, asset_id=job['asset_id'],
        trip_id=f"{run_id}:{job['asset_id']}:trip1",
        payload=dict(
            job_id=job['job_id'], driver_id=job['driver_id'], delivery_priority=job['delivery_priority'],
            cargo_sensitivity=job['cargo_sensitivity'], status=status,
            current_stop_sequence=job['current_stop_sequence'], total_stops=job['total_stops'],
            remaining_dwell_before_target_s=job['remaining_dwell_before_target_s'],
            delivery_window_start=utc_text(end - timedelta(hours=1)), delivery_window_end=utc_text(end),
            planned_route_id=job['planned_route_id'],
            candidate_routes=[dict(route_id=r['route_id'],
                                   segments=[dict(segment_id=s, direction_id=d) for s, d in r['segments']])
                              for r in cfg['routes']]))
    return validate(event, 'delivery_job')
