"""Paced synthetic Kafka publisher with bounded retries and per-run clock events.

Run inside Condense's development terminal (or another authorized producer host).
Credentials come from process environment; absent SASL password prompts via tty.
Ctrl-C requests graceful stop and marks the current run paused rather than ended.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from importlib.resources import files
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import signal
import sys
import threading
import time
import uuid

from adapters.condense.kafka_config import check_resources, connection_settings, ensure_topics, ConfigurationError
from core.contracts import validate
from core.events import utc_text
from sim.generate import check_config, positions, public_segments
from sim.jobs import job_event, load_jobs

LOG = logging.getLogger(__name__)


class PublishStopped(Exception):
    pass


def publish_record(producer, topic, event, key, stop, attempts=3, wait=None, partition=None):
    """Confirmed delivery before progressing; retries reuse identical event bytes.

    A timed-out delivery may have reached Kafka. Stable IDs permit downstream
    dedupe, but this is not exactly-once publishing across process restarts.
    """
    wait = stop.wait if wait is None else wait
    data = json.dumps(event, allow_nan=False).encode()
    for attempt in range(attempts):
        if stop.is_set():
            raise PublishStopped()
        result = []
        try:
            producer.produce(topic, key=key.encode(), value=data,
                             on_delivery=lambda error, message, target=result: target.append(error),
                             **({'partition': partition} if partition is not None else {}))
            # poll in small increments: serve delivery callbacks and Ctrl-C.
            deadline = time.monotonic() + 12
            while not result and not stop.is_set() and time.monotonic() < deadline:
                producer.poll(.2)
            if result and result[0] is None:
                return
        except BufferError:
            producer.poll(.2)
        if stop.is_set():
            raise PublishStopped()
        if attempt + 1 < attempts:
            LOG.warning('sim_publish_retry attempt=%s', attempt + 1)
            if wait(min(2 ** attempt, 4)):
                raise PublishStopped()
    raise RuntimeError('sim_delivery_unconfirmed')


def clock_event(run_id, sequence, scenario_now, lifecycle, speedup, allowed_lateness_s, finalization_delay_s, now):
    event = dict(schema_version='1.0', event_type='sim_control',
                 event_id=hashlib.sha256(f'{run_id}:control:{sequence}'.encode()).hexdigest(),
                 sim_run_id=run_id, producer_id='configure26-simulator', event_time=scenario_now,
                 ingested_at=now, processed_at=now, revision=1,
                 payload=dict(scenario_now=scenario_now, sequence=sequence,
                              mode='real_time' if speedup == 1 else 'accelerated', lifecycle=lifecycle,
                              allowed_lateness_s=allowed_lateness_s, finalization_delay_s=finalization_delay_s))
    return validate(event, 'sim_control')


def publish_cycle(config, producer, topic, control_topic, run_id, start, seed, speedup, stop,
                  allowed_lateness_s=5, finalization_delay_s=10, monotonic=time.monotonic,
                  now=lambda: utc_text(datetime.now(timezone.utc)), send=publish_record, evidence_topic=None,
                  jobs_topic=None, jobs_config=None):
    if not math.isfinite(speedup) or speedup <= 0:
        raise ValueError('speedup must be finite and positive')
    if (not math.isfinite(allowed_lateness_s) or allowed_lateness_s < 0
            or not math.isfinite(finalization_delay_s) or finalization_delay_s < allowed_lateness_s):
        raise ValueError('invalid finalization bounds')
    c = deepcopy(config)
    c['start_time'] = utc_text(start)
    check_config(c)
    scenario_now = c['start_time']
    sequence = 0
    count = 0
    deadline_origin = monotonic()

    def control(lifecycle):
        nonlocal sequence
        event = clock_event(run_id, sequence, scenario_now, lifecycle, speedup,
                            allowed_lateness_s, finalization_delay_s, now())
        send(producer, control_topic, event, run_id, stop)
        if evidence_topic:
            send(producer, evidence_topic, event, run_id, stop, partition=0)
        sequence += 1

    if evidence_topic:
        # Explicit synthetic closed-world upper bound, not observed fleet density.
        # At most vehicle_count scenario vehicles can occupy any segment. This
        # feed uses no true_quality values or slowdown labels.
        generated = list(positions(c, seed, run_id, now()))
        end = utc_text(datetime.fromisoformat(generated[-1]['event_time']) + timedelta(seconds=c['sample_interval_s']))
        for ref in public_segments(c):
            stamp=now(); segment=ref['segment_id']; direction=ref['direction_id']
            traffic=dict(schema_version='1.0',event_type='segment_traffic',event_id=hashlib.sha256(f'{run_id}:traffic:{segment}:{direction}'.encode()).hexdigest(),
                sim_run_id=run_id,producer_id='configure26-synthetic-traffic-upper-bound',event_time=end,
                ingested_at=stamp,processed_at=stamp,revision=1,segment_id=segment,direction_id=direction,
                payload=dict(interval_start=c['start_time'],interval_end=end,vehicle_count=c['vehicle_count'],
                    density_vehicles_per_km=c['vehicle_count']/ref['payload']['length_km'],
                    density_reason='synthetic_closed_world_upper_bound_not_real_traffic'))
            validate(traffic,'segment_traffic')
            send(producer,evidence_topic,traffic,segment,stop,partition=0)
    jobs_cfg = jobs_config if jobs_config is not None else (load_jobs() if jobs_topic else None)
    job_rev, last_job_time, last_event = 0, start, {}
    if jobs_topic:
        # Each asset's last position ends its job; heartbeats keep job state inside topic retention.
        for e in positions(c, seed, run_id, now()):
            last_event[e['asset_id']] = e['event_time']

    def publish_jobs(event_time, only=None, status='active'):
        nonlocal job_rev
        job_rev += 1
        for job in jobs_cfg['jobs']:
            if only is None or job['asset_id'] == only:
                send(producer, jobs_topic, job_event(jobs_cfg, job, run_id, start, event_time, now(), job_rev, status),
                     job['asset_id'], stop)

    if jobs_topic:
        publish_jobs(start)
    control('started')
    LOG.info('sim_cycle_started run=%s speedup=%s', run_id, speedup)
    try:
        for event in positions(c, seed, run_id, now()):
            target = deadline_origin + (datetime.fromisoformat(event['event_time']) - start).total_seconds() / speedup
            if stop.wait(max(0, target - monotonic())):
                raise PublishStopped()
            # Stamps reflect actual emission, not time the cycle was created.
            event['ingested_at'] = event['processed_at'] = now()
            validate(event, 'position')
            send(producer, topic, event, event['asset_id'], stop)
            scenario_now = event['event_time']
            if jobs_topic:
                t = datetime.fromisoformat(event['event_time'])
                if (t - last_job_time).total_seconds() >= jobs_cfg['heartbeat_s']:
                    last_job_time = t
                    publish_jobs(t)
                if last_event.get(event['asset_id']) == event['event_time']:
                    publish_jobs(t, only=event['asset_id'], status='completed')
            count += 1
            if count == 1:
                LOG.info('sim_first_position_confirmed run=%s', run_id)
            if count % 100 == 0:
                control('running')
                LOG.info('sim_progress run=%s confirmed_positions=%s', run_id, count)
        control('ended')
        LOG.info('sim_cycle_confirmed run=%s positions=%s', run_id, count)
        return count, datetime.fromisoformat(scenario_now)
    except (PublishStopped, KeyboardInterrupt):
        # Best-effort pause on a fresh stop flag. An unconfirmed in-flight record
        # can still arrive; paused is operational status, never a flush barrier.
        try:
            pause = clock_event(run_id, sequence, scenario_now, 'paused', speedup,
                                allowed_lateness_s, finalization_delay_s, now())
            send(producer, control_topic, pause, run_id, threading.Event(), attempts=1)
        except Exception:
            LOG.warning('sim_pause_control_unconfirmed')
        raise PublishStopped() from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario', type=Path)
    parser.add_argument('--run-label', default='road-demo')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--speedup', type=float, default=1)
    parser.add_argument('--cycles', type=int, default=0, help='0 = continuous, positive = finite cycles')
    parser.add_argument('--allowed-lateness-s', type=float, default=5, help='PROPOSED dev clock bound')
    parser.add_argument('--finalization-delay-s', type=float, default=10, help='PROPOSED dev clock bound')
    args = parser.parse_args()
    if (args.cycles < 0 or not math.isfinite(args.speedup) or args.speedup <= 0
            or not math.isfinite(args.allowed_lateness_s) or args.allowed_lateness_s < 0
            or not math.isfinite(args.finalization_delay_s) or args.finalization_delay_s < args.allowed_lateness_s):
        parser.error('cycles >= 0, speedup > 0 and finite bounds with finalization-delay >= allowed-lateness required')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s', stream=sys.stdout)
    env = dict(os.environ)
    if env.get('KAFKA_SECURITY_PROTOCOL', '').startswith('SASL') and not env.get('KAFKA_SASL_PASSWORD'):
        import getpass
        env['KAFKA_SASL_PASSWORD'] = getpass.getpass('Kafka password: ')
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda signum, frame: stop.set())
    producer = None
    try:
        check_resources(env, ('KAFKA_INPUT_TOPIC', 'KAFKA_CONTROL_TOPIC'))
        if env['KAFKA_INPUT_TOPIC'] == env['KAFKA_CONTROL_TOPIC']:
            raise ValueError('position and control topics must differ')
        config = connection_settings(env)
        from confluent_kafka import Producer
        from confluent_kafka.admin import AdminClient
        evidence_topic=env.get('KAFKA_EVIDENCE_TOPIC') or None
        jobs_topic=env.get('KAFKA_JOBS_TOPIC') or None
        required=[env['KAFKA_INPUT_TOPIC'],env['KAFKA_CONTROL_TOPIC']]
        if jobs_topic:
            check_resources(env,('KAFKA_JOBS_TOPIC',))
            if jobs_topic in required or jobs_topic==env.get('KAFKA_EVIDENCE_TOPIC'):raise ValueError('jobs topic must differ')
            required.append(jobs_topic)
        if evidence_topic:
            check_resources(env,('KAFKA_EVIDENCE_TOPIC',))
            if evidence_topic in required:raise ValueError('evidence topic must differ')
            required.append(evidence_topic)
        ensure_topics(AdminClient(config),required)
        producer = Producer({**config, 'enable.idempotence': True, 'delivery.timeout.ms': 10000,
                             'partitioner': 'consistent',
                             'queue.buffering.max.messages': 1000})
        scenario = json.loads(args.scenario.read_text() if args.scenario else files('sim').joinpath('scenarios/highway.json').read_text())
        check_config(scenario)
        label = args.run_label + '-' + uuid.uuid4().hex[:12]
        cycle, start = 0, datetime.now(timezone.utc)
        while not stop.is_set() and (args.cycles == 0 or cycle < args.cycles):
            cycle += 1
            _, end = publish_cycle(scenario, producer, env['KAFKA_INPUT_TOPIC'], env['KAFKA_CONTROL_TOPIC'],
                                   f'{label}-{cycle:06d}', start, args.seed, args.speedup, stop,
                                   args.allowed_lateness_s, args.finalization_delay_s, evidence_topic=evidence_topic,
                                   jobs_topic=jobs_topic)
            # Accelerated scenario time never jumps backwards between cycles.
            start = max(datetime.now(timezone.utc), end + timedelta(seconds=scenario['sample_interval_s']))
    except PublishStopped:
        LOG.info('sim_stopped')
    except Exception as error:
        LOG.error('sim_failed type=%s', type(error).__name__)
        if isinstance(error, ConfigurationError):
            LOG.error('%s', error)
        raise SystemExit(1)
    finally:
        if producer is not None:
            producer.flush(12)


if __name__ == '__main__':
    main()
