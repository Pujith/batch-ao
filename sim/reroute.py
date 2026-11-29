"""Demo driver follows a confirmed same-run route recommendation at the fork."""
from copy import deepcopy
from datetime import datetime, timedelta
from importlib.resources import files
import hashlib
import json
import logging
import math
import time

from adapters.condense.kafka_config import check_resources, error_label
from core.contracts import validate
from core.events import utc_text
from core.routing import polyline_length_m
from sim.generate import drive, positions


LOG = logging.getLogger(__name__)


class DecisionReader:
    """Read new decisions only, without joining a processing worker's group."""
    def __init__(self, env, connection):
        from confluent_kafka import Consumer, TopicPartition
        check_resources(env, ('KAFKA_DECISIONS_TOPIC', 'KAFKA_CONSUMER_GROUP'))
        self.topic = env['KAFKA_DECISIONS_TOPIC']
        self.consumer = Consumer({**connection, 'group.id': env['KAFKA_CONSUMER_GROUP'],
                                  'enable.auto.commit': False, 'allow.auto.create.topics': False,
                                  'max.poll.interval.ms': 3600000, 'queued.max.messages.kbytes': 1024})
        try:
            metadata = self.consumer.list_topics(timeout=10)
            topic = metadata.topics.get(self.topic)
            if topic is None or topic.error:
                raise RuntimeError('sim_decisions_topic_unavailable')
            offsets = []
            for partition in topic.partitions:
                _, high = self.consumer.get_watermark_offsets(TopicPartition(self.topic, partition), timeout=10)
                offsets.append(TopicPartition(self.topic, partition, high))
            self.consumer.assign(offsets)
        except Exception:
            self.consumer.close()
            raise

    def choose(self, run_id, at_time, stop, timeout_s=30):
        deadline = time.monotonic() + timeout_s
        latest = None
        received = 0
        matching = 0
        while not stop.is_set() and time.monotonic() < deadline:
            message = self.consumer.poll(.2)
            if message is None:
                if latest is not None:
                    payload = latest['payload']
                    if (payload['recommended_route_id'] == 'R_B' and payload['job']['status'] == 'active'
                            and payload['current']['segment_id'] == 'HW_APPROACH'
                            and any(r['route_id'] == 'R_B' for r in payload['routes'])):
                        return 'R_B'
                continue
            received += 1
            if message.error():
                raise RuntimeError('sim_decisions_poll_failed_' + error_label(message.error()))
            try:
                event = json.loads(message.value())
                if event.get('event_type') != 'route_costs':
                    continue
                validate(event, 'route_costs')
            except (ValueError, TypeError, KeyError):
                continue
            if (event['sim_run_id'] == run_id and event['asset_id'] == 'TRUCK_004'
                    and event['job_id'] == 'JOB_9924' and event['event_time'] <= at_time
                    and (datetime.fromisoformat(at_time) - datetime.fromisoformat(event['event_time'])).total_seconds() <= 60
                    and (latest is None or event['revision'] > latest['revision'])):
                matching += 1
                latest = event
        if stop.is_set():
            return None
        LOG.error('sim_route_wait_timeout run=%s received=%s matching=%s recommended=%s',
                  run_id, received, matching, latest['payload']['recommended_route_id'] if latest else 'none')
        raise RuntimeError('sim_reroute_recommendation_timeout')

    def close(self):
        self.consumer.close()


def detour_positions(template, start):
    """Emit continuous GPS along the configured detour and shared recovery leg."""
    network = json.loads(files('config').joinpath('route-network.dev.json').read_text())
    refs = json.loads(files('config').joinpath('reference-segments.dev.json').read_text())
    legs = network['segments'] + [{'polyline': next(r['payload']['polyline'] for r in refs
                                                   if r['segment_id'] == 'HW_RECOVERY')}]
    elapsed, odometer, sequence = 0.0, 1000.0, 0
    speed = 60.0  # Explicit synthetic detour assumption, km/h.
    for leg in legs:
        poly = leg['polyline']
        for a, b in zip(poly, poly[1:]):
            length = polyline_length_m([a, b])
            heading = math.degrees(math.atan2((b[1] - a[1]) * math.cos(math.radians(a[0])), b[0] - a[0])) % 360
            distance = 0.0
            while distance < length - 1e-7:
                event = deepcopy(template)
                event['event_id'] = hashlib.sha256(f"{event['sim_run_id']}:TRUCK_004:detour:{sequence}".encode()).hexdigest()
                event['event_time'] = event['timestamp'] = utc_text(start + timedelta(seconds=elapsed))
                fraction = distance / length
                event['payload'].update(latitude=a[0] + (b[0] - a[0]) * fraction,
                                        longitude=a[1] + (b[1] - a[1]) * fraction,
                                        speed_kmh=speed, heading_deg=heading, odometer_km=(odometer + distance) / 1000)
                yield validate(event, 'position')
                duration = min(1.0, (length - distance) / (speed / 3.6))
                distance += speed / 3.6 * duration
                elapsed += duration
                sequence += 1
            odometer += length


def rerouting_positions(config, seed, run_id, emitted_at, choose, stop, now):
    """Three probe trucks first, then the fourth waits for a decision at the fork."""
    probes = deepcopy(config)
    probes['vehicle_count'] = 3
    last = None
    for event in positions(probes, seed, run_id, emitted_at):
        last = event
        yield event
    # Give downstream matching/pass/scoring time before introducing the fourth job.
    departure = datetime.fromisoformat(last['event_time']) + timedelta(seconds=15)
    fourth = deepcopy(config)
    fourth['start_time'] = utc_text(departure - timedelta(seconds=3 * config['vehicle_departure_gap_s']))
    approach = None
    for event in drive(fourth, 3, seed, run_id, emitted_at):
        if event['payload']['odometer_km'] >= 1.0:
            fork_time = event['event_time']
            break
        approach = event
        yield event
    else:
        raise RuntimeError('sim_reroute_fork_missing')
    route = choose(run_id, fork_time, stop)
    if route != 'R_B':
        raise RuntimeError('sim_reroute_recommendation_required')
    # Waiting for the worker is real elapsed time. Never backdate the resumed GPS.
    resumed = max(datetime.fromisoformat(fork_time), datetime.fromisoformat(now()))
    yield from detour_positions(approach, resumed)
