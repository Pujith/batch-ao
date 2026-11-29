"""Decision worker adapter and simulator job events, with broker doubles (no network)."""
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import unittest

from adapters.condense import decision_worker as dw
from adapters.condense.app import main as app_main
from adapters.condense.kafka_config import ConfigurationError
from core.contracts import validate
from core.scoring import SegmentScorer
from sim.jobs import job_event, load_jobs
from sim.publish import publish_cycle
from tests import test_scoring

ROOT = Path(__file__).parents[1]
ENV = {
    'KAFKA_BOOTSTRAP_SERVERS': 'broker.invalid:9092', 'KAFKA_SECURITY_PROTOCOL': 'PLAINTEXT', 'KAFKA_TOPIC_PREFIX': 't_',
    'KAFKA_INPUT_TOPIC': 't_-matched', 'KAFKA_RQI_TOPIC': 't_-rqi', 'KAFKA_JOBS_TOPIC': 't_-jobs',
    'KAFKA_OUTPUT_TOPIC': 't_-decisions', 'KAFKA_CONSUMER_GROUP': 't_-decisions-v1', 'ROAD_QI_ROUTING_PROFILE': 'proposed-dev',
}
START = datetime(2026, 11, 29, tzinfo=timezone.utc)


class Msg:
    def __init__(self, topic, offset, event, partition=0):
        self._t, self._o, self._p, self._v = topic, offset, partition, json.dumps(event).encode()

    def topic(self): return self._t
    def offset(self): return self._o
    def partition(self): return self._p
    def value(self): return self._v
    def error(self): return None


class Consumer:
    def __init__(self, messages, stopper, highs):
        self.messages, self.stopper, self.highs, self.assigned, self.closed = list(messages), stopper, highs, None, False

    def list_topics(self, timeout=None):
        t = type('T', (), {'error': None, 'partitions': {0: object()}})()
        return type('M', (), {'topics': {ENV[k]: t for k in ('KAFKA_INPUT_TOPIC', 'KAFKA_RQI_TOPIC', 'KAFKA_JOBS_TOPIC', 'KAFKA_OUTPUT_TOPIC')}})()

    def get_watermark_offsets(self, tp, timeout=None): return 0, self.highs[tp.topic]
    def assign(self, parts): self.assigned = parts

    def poll(self, timeout):
        if self.messages:
            return self.messages.pop(0)
        self.stopper.set()
        return None

    def close(self): self.closed = True


class Producer:
    def __init__(self, fail=False):
        self.sent, self.fail, self._cb = [], fail, []

    def produce(self, topic, key, value, on_delivery):
        self.sent.append((topic, key, json.loads(value)))
        self._cb.append(on_delivery)

    def flush(self, timeout=None):
        for cb in self._cb:
            cb(RuntimeError('x') if self.fail else None, None)
        self._cb = []
        return 0


class DecisionWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_scoring.ScoringTests.setUpClass.__func__(cls)
        scorer, cls.rqi = SegmentScorer(cls.refs, cls.c), []
        for e in cls.evidence:
            cls.rqi.extend(scorer.handle(e, test_scoring.NOW))
        cfg = load_jobs()
        cls.jobs = [job_event(cfg, j, 'score-proof', START, START, test_scoring.NOW, 1) for j in cfg['jobs']]
        cls.cfg = cfg

    def messages(self):
        evs = sorted(self.jobs + self.rqi + self.matched, key=lambda e: (e['event_time'], e['event_type'] != 'delivery_job'))
        topic = {'delivery_job': ENV['KAFKA_JOBS_TOPIC'], 'rqi_segment': ENV['KAFKA_RQI_TOPIC'], 'matched_position': ENV['KAFKA_INPUT_TOPIC']}
        counters, out = {}, []
        for e in evs:
            t = topic[e['event_type']]
            out.append(Msg(t, counters.get(t, 0), e))
            counters[t] = counters.get(t, 0) + 1
        return out, counters

    def run_worker(self, messages, highs, producer=None):
        stop = threading.Event()
        consumer = Consumer(messages, stop, highs)
        producer = producer or Producer()
        runner = dw.run(ENV, consumer_factory=lambda cfg: consumer, producer_factory=lambda cfg: producer, stopped=stop.is_set)
        return runner, consumer, producer

    def test_publishes_valid_outputs_keyed_by_job_when_nothing_is_replayed(self):
        msgs, counts = self.messages()
        runner, consumer, producer = self.run_worker(msgs, {k: 0 for k in counts})
        self.assertTrue(producer.sent)
        for topic, key, event in producer.sent:
            self.assertEqual(topic, ENV['KAFKA_OUTPUT_TOPIC'])
            self.assertEqual(key.decode() if isinstance(key, bytes) else key, event['job_id'])
            validate(event, event['event_type'])
        self.assertEqual(runner.published, len(producer.sent))
        self.assertTrue(consumer.closed)
        self.assertEqual(len(consumer.assigned), 3)

    def test_history_before_the_start_offsets_only_rebuilds_state(self):
        msgs, counts = self.messages()
        runner, _, producer = self.run_worker(msgs, dict(counts))  # everything is "history"
        self.assertEqual((producer.sent, runner.published, runner.replayed), ([], 0, len(msgs)))

    def test_invalid_records_are_dropped_not_fatal(self):
        msgs, counts = self.messages()
        bad = Msg(ENV['KAFKA_RQI_TOPIC'], 999, {'event_type': 'rqi_segment', 'nonsense': True})
        runner, _, producer = self.run_worker([bad] + msgs, {k: 0 for k in counts})
        self.assertEqual(runner.dropped, 1)
        self.assertTrue(producer.sent)

    def test_unconfirmed_output_stops_the_worker(self):
        msgs, counts = self.messages()
        with self.assertRaises(RuntimeError) as ctx:
            self.run_worker(msgs, {k: 0 for k in counts}, Producer(fail=True))
        self.assertEqual(str(ctx.exception), 'decision_output_unconfirmed')

    def test_configuration_guards(self):
        for drop in ('KAFKA_JOBS_TOPIC', 'KAFKA_CONSUMER_GROUP'):
            with self.assertRaises(ConfigurationError):
                dw.topics({k: v for k, v in ENV.items() if k != drop})
        with self.assertRaises(ConfigurationError):
            dw.topics({**ENV, 'KAFKA_OUTPUT_TOPIC': 'other.team-topic'})
        with self.assertRaises(ValueError):
            dw.topics({**ENV, 'KAFKA_OUTPUT_TOPIC': ENV['KAFKA_RQI_TOPIC']})
        with self.assertRaises(ValueError) as ctx:
            dw.load_parameters({k: v for k, v in ENV.items() if k != 'ROAD_QI_ROUTING_PROFILE'})
        self.assertIn('not_ratified', str(ctx.exception))

    def test_app_dispatches_the_decide_stage(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {'ROAD_QI_STAGE': 'decide'}), mock.patch.object(dw, 'main') as m:
            app_main()
        m.assert_called_once()

    def test_environment_template_declares_every_required_variable(self):
        names = {x['env_name'] for x in json.loads((ROOT / 'deploy/condense/road-qi-decisions-variables.json').read_text())}
        self.assertLessEqual({'KAFKA_INPUT_TOPIC', 'KAFKA_RQI_TOPIC', 'KAFKA_JOBS_TOPIC', 'KAFKA_OUTPUT_TOPIC',
                              'KAFKA_CONSUMER_GROUP', 'ROAD_QI_STAGE', 'ROAD_QI_ROUTING_PROFILE'}, names)
        for x in json.loads((ROOT / 'deploy/condense/road-qi-decisions-variables.json').read_text()):
            self.assertLessEqual(len(x['about_variable']), 45)


class SimulatorJobTests(unittest.TestCase):
    def test_publisher_sends_job_heartbeats_and_completion_without_changing_positions(self):
        sent = []
        config = json.loads((ROOT / 'sim/scenarios/highway.json').read_text())
        publish_cycle(config, None, 'raw', 'clock', 'jobs-run', START, 42, 1e9, threading.Event(),
                      send=lambda p, t, e, k, st, **kw: sent.append((t, e, k)), jobs_topic='jobs')
        jobs = [(e, k) for t, e, k in sent if t == 'jobs']
        pos = [e for t, e, k in sent if t == 'raw']
        self.assertEqual(len(pos), 1108)
        for e, key in jobs:
            validate(e, 'delivery_job')
            self.assertEqual(key, e['asset_id'])
        first = [e for e, _ in jobs if e['revision'] == 1]
        self.assertEqual(len(first), 3)
        self.assertGreater(max(e['revision'] for e, _ in jobs), 3)  # heartbeats
        done = [e for e, _ in jobs if e['payload']['status'] == 'completed']
        self.assertEqual(sorted(e['asset_id'] for e in done), ['TRUCK_001', 'TRUCK_002', 'TRUCK_003'])
        for e in done:  # a job completes exactly when its vehicle's last position is published
            last = max(p['event_time'] for p in pos if p['asset_id'] == e['asset_id'])
            self.assertEqual(e['event_time'], last)
        self.assertTrue(all('true_quality' not in json.dumps(e) for e, _ in jobs))
        self.assertEqual(len({e['event_id'] for e, _ in jobs}), len(jobs))  # stable unique identities


if __name__ == '__main__':
    unittest.main()
