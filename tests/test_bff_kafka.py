"""BFF Kafka source: projection, freshness, validation drops and consumer behaviour (broker doubles)."""
from copy import deepcopy
import json
import unittest

from adapters.condense.kafka_config import ConfigurationError
from api.kafka_source import KafkaReader, MATCHED_TAIL, Store
from core.scoring import SegmentScorer
from tests import test_routing, test_scoring  # module imports so their tests are not collected twice

ENV = {
    'KAFKA_BOOTSTRAP_SERVERS': 'broker.invalid:9092', 'KAFKA_SECURITY_PROTOCOL': 'PLAINTEXT',
    'KAFKA_TOPIC_PREFIX': 't_', 'KAFKA_RQI_TOPIC': 't_-rqi', 'KAFKA_MATCHED_TOPIC': 't_-matched',
    'KAFKA_CONSUMER_GROUP': 't_-bff-test',
}


def clock(values):
    it = iter(values)
    last = [0.0]

    def tick():
        try:
            last[0] = next(it)
        except StopIteration:
            pass
        return last[0]
    return tick


class Msg:
    def __init__(self, event):
        self._v = json.dumps(event).encode() if not isinstance(event, bytes) else event

    def value(self): return self._v
    def error(self): return None


class FakeConsumer:
    def __init__(self, reader, messages, low=0, high=0):
        self.reader, self.messages, self.low, self.high = reader, list(messages), low, high
        self.assigned = None
        self.closed = False

    def list_topics(self, timeout=None):
        part = type('T', (), {'error': None, 'partitions': {0: object(), 1: object()}})()
        return type('M', (), {'topics': {ENV['KAFKA_RQI_TOPIC']: part, ENV['KAFKA_MATCHED_TOPIC']: part}})()

    def get_watermark_offsets(self, tp, timeout=None): return self.low, self.high
    def assign(self, parts): self.assigned = parts

    def poll(self, timeout):
        if self.messages:
            return self.messages.pop(0)
        self.reader.stop()
        return None

    def close(self): self.closed = True


class BffKafkaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_scoring.ScoringTests.setUpClass.__func__(cls)
        scorer = SegmentScorer(cls.refs, cls.c)
        for e in cls.evidence:
            scorer.handle(e, test_scoring.NOW)
        cls.rqi = [deepcopy(v) for v in scorer.last.values()]

    def store(self):
        s = Store()
        for e in self.rqi + self.matched:
            s.apply(e)
        return s

    def test_segments_join_reference_with_latest_rqi(self):
        segs = {s['segment_id']: s for s in self.store().segments()}
        self.assertEqual(set(segs), {'HW_APPROACH', 'HW_SLOW', 'HW_RECOVERY', 'DETOUR_1', 'DETOUR_2', 'DETOUR_3'})
        for d in ('DETOUR_1', 'DETOUR_2', 'DETOUR_3'):  # drawn for routes, but nothing has driven them
            self.assertTrue(segs[d]['route_only'])
            self.assertEqual((segs[d]['rqi']['class'], segs[d]['rqi']['freshness']), ('unknown', 'unknown'))
            self.assertIn('Route-only', segs[d]['rqi']['reason'])
        slow = segs['HW_SLOW']['rqi']
        self.assertEqual(slow['class'], 'poor')
        self.assertEqual(slow['freshness'], 'fresh')
        self.assertEqual(slow['evidence']['n_vehicles'], 3)
        self.assertIn('not measured physical roughness', slow['reason'])  # RQI 0 caveat
        self.assertEqual(segs['HW_APPROACH']['rqi']['class'], 'unknown')
        self.assertIsNone(segs['HW_APPROACH']['rqi']['rqi'])
        self.assertTrue(all(s['polyline'] for s in segs.values()))
        self.assertFalse(any(segs[k].get('route_only') for k in ('HW_APPROACH', 'HW_SLOW', 'HW_RECOVERY')))

    def test_unknown_segment_without_record_is_not_good(self):
        s = Store()
        for seg in s.segments():
            self.assertEqual((seg['rqi']['class'], seg['rqi']['freshness'], seg['rqi']['rqi']), ('unknown', 'unknown', None))

    def test_expired_evidence_becomes_stale_unknown_and_keeps_last_observed(self):
        s = self.store()
        later = deepcopy(self.matched[-1])
        later['event_time'] = later['timestamp'] = '2026-11-29T05:00:00.000Z'
        later['event_id'] = 'later-event'
        self.assertTrue(s.apply(later))
        slow = next(x for x in s.segments() if x['segment_id'] == 'HW_SLOW')['rqi']
        self.assertEqual((slow['class'], slow['freshness'], slow['rqi']), ('unknown', 'stale', None))
        self.assertEqual(slow['last_observed_class'], 'poor')
        self.assertEqual(slow['state_change'], 'to_unknown')

    def test_vehicles_are_latest_position_and_old_ones_drop_out(self):
        s = self.store()
        vs = s.vehicles()
        self.assertTrue(vs)
        for v in vs:
            self.assertIsInstance(v['latitude'], float)
            self.assertIsNone(v['hazard_distance_m'])
        later = deepcopy(self.matched[-1])
        later['event_time'] = later['timestamp'] = '2026-11-29T05:00:00.000Z'
        later['event_id'] = 'later-event'
        s.apply(later)
        self.assertEqual([v['asset_id'] for v in s.vehicles()], [later['asset_id']])

    def test_older_revision_and_position_do_not_overwrite(self):
        s = self.store()
        slow = next(e for e in self.rqi if e['segment_id'] == 'HW_SLOW')
        older = deepcopy(slow)
        older['revision'] = slow['revision'] - 1
        self.assertFalse(s.apply(older))
        self.assertEqual(s.dropped['older_revision'], 1)
        dup = deepcopy(self.matched[-1])
        self.assertFalse(s.apply(dup))
        self.assertEqual(s.dropped['older_position'], 1)

    def test_invalid_and_unexpected_events_are_counted_not_fatal(self):
        s = Store()
        bad = deepcopy(self.rqi[0])
        bad['payload']['confidence'] = 7
        self.assertFalse(s.apply(bad))
        self.assertFalse(s.apply({'event_type': 'sim_control'}))
        self.assertEqual(dict(s.dropped), {'invalid_rqi_segment': 1, 'unexpected_event_type': 1})

    def test_metrics_report_unavailable_hazard_and_alert_stages(self):
        m = self.store().metrics()
        self.assertIsNone(m['active_hazards'])
        self.assertIsNone(m['open_alerts'])
        self.assertEqual(m['poor_segments'], 1)
        meta = m['meta']
        self.assertEqual(meta['source'], 'kafka')
        caps = meta['capabilities']
        self.assertFalse(any(caps[k] for k in ('hazards', 'alerts', 'routes', 'jobs', 'health', 'idle')))
        self.assertTrue(caps['pipeline'])
        self.assertIn('PROPOSED', meta['note'])

    def test_driver_route_follows_directed_chain(self):
        s = self.store()
        asset = s.vehicles()[0]['asset_id']
        me = s.driver_me(asset)
        self.assertIsNone(s.driver_me('NOPE'))
        self.assertEqual([leg['segment_id'] for leg in me['route']][-1], 'HW_RECOVERY')
        self.assertTrue(all(leg['class'] in ('good', 'degraded', 'poor', 'unknown') for leg in me['route']))

    def test_meta_reports_message_age_on_wall_clock(self):
        s = Store(clock=clock([100.0, 130.0]))
        s.apply(self.rqi[0])
        self.assertEqual(s.meta()['kafka']['last_message_age_s'], 30.0)

    # ------------------------------------------------------------ reader
    def test_reader_assigns_all_partitions_with_bounded_matched_tail(self):
        store, holder = Store(), {}
        reader = KafkaReader(store, ENV, consumer_factory=lambda cfg: holder.setdefault(
            'c', FakeConsumer(reader, [Msg(self.rqi[0]), Msg(self.matched[0]), Msg(b'not json')], low=10, high=10 + MATCHED_TAIL * 3)))
        reader.run()
        starts = {(p.topic, p.partition): p.offset for p in holder['c'].assigned}
        self.assertEqual(starts[(ENV['KAFKA_RQI_TOPIC'], 0)], 10)  # full retained history
        self.assertEqual(starts[(ENV['KAFKA_MATCHED_TOPIC'], 1)], 10 + MATCHED_TAIL * 2)  # bounded tail
        self.assertEqual(len(starts), 4)
        self.assertEqual(store.applied['rqi_segment'], 1)
        self.assertEqual(store.applied['matched_position'], 1)
        self.assertEqual(store.dropped['unparsable'], 1)
        self.assertTrue(holder['c'].closed)
        self.assertFalse(store.connected)
        self.assertNotIn('enable.auto.commit', ENV)
        self.assertFalse(reader.config['enable.auto.commit'])  # never commits offsets

    def test_reader_retries_after_connection_failure(self):
        store, calls = Store(), []
        reader = KafkaReader(store, ENV, consumer_factory=lambda cfg: calls.append(1) or (
            (_ for _ in ()).throw(RuntimeError('boom')) if len(calls) == 1 else FakeConsumer(reader, [Msg(self.rqi[0])])))
        reader._stop.wait = lambda t: None  # no real sleeping in tests
        reader.run()
        self.assertEqual(len(calls), 2)
        self.assertEqual(store.applied['rqi_segment'], 1)

    def test_missing_settings_name_variables_without_values(self):
        env = {k: v for k, v in ENV.items() if k != 'KAFKA_RQI_TOPIC'}
        with self.assertRaises(ConfigurationError) as ctx:
            KafkaReader(Store(), env)
        self.assertIn('KAFKA_RQI_TOPIC', str(ctx.exception))
        self.assertNotIn('broker.invalid', str(ctx.exception))

    def test_topics_outside_assigned_prefix_are_rejected(self):
        with self.assertRaises(ConfigurationError):
            KafkaReader(Store(), {**ENV, 'KAFKA_MATCHED_TOPIC': 'other-team.matched'})


class BffDecisionTests(unittest.TestCase):
    """Route and SLA decisions from the Condense decide stage, produced here by the real planner."""

    @classmethod
    def setUpClass(cls):
        cls.run_all = staticmethod(test_routing.RoutingTests.run_all)
        test_routing.RoutingTests.setUpClass.__func__(cls)

    def store(self, outputs=None):
        s = Store()
        for e in self.rqi + self.matched + (self.out if outputs is None else outputs):
            s.apply(e)
        return s

    def test_decisions_are_off_until_events_or_a_topic_exist(self):
        s = Store()
        self.assertFalse(s.decisions_enabled())
        self.assertFalse(s.meta()['capabilities']['jobs'])
        s2 = self.store()
        caps = s2.meta()['capabilities']
        self.assertTrue(all(caps[k] for k in ('routes', 'jobs', 'alerts')))
        self.assertFalse(any(caps[k] for k in ('hazards', 'health', 'idle')))  # still no such stages

    def test_jobs_view_uses_latest_revision_and_shows_outcomes(self):
        jobs = {j['job_id']: j for j in self.store().jobs_view()}
        self.assertEqual(set(jobs), {'JOB_9921', 'JOB_9922', 'JOB_9923'})
        self.assertTrue(all(j['status'] == 'completed' for j in jobs.values()))  # the run ended: every truck arrived
        self.assertEqual((jobs['JOB_9921']['sla_status'], jobs['JOB_9922']['sla_status']), ('late', 'on_track'))
        self.assertGreater(jobs['JOB_9921']['delay_estimate_s'], 0)
        self.assertEqual(jobs['JOB_9921']['routes'], [])
        # mid-run snapshot: only events up to the first minute
        early = [o for o in self.out if o['event_time'] < '2026-11-29T00:00:30.000Z']
        mid = {j['job_id']: j for j in self.store(early).jobs_view()}
        self.assertEqual(mid['JOB_9921']['status'], 'active')
        self.assertEqual(sorted(r['route_id'] for r in mid['JOB_9921']['routes']), ['R_A', 'R_B'])
        self.assertEqual(mid['JOB_9921']['recommended_route_id'], 'R_A')

    def test_alerts_are_open_only_and_close_on_clear(self):
        mid = [o for o in self.out if o['event_time'] < '2026-11-29T00:03:00.000Z']
        open_now = self.store(mid).alerts()
        self.assertEqual([(a['asset_id'], a['severity'], a['alert_type']) for a in open_now], [('TRUCK_001', 'critical', 'sla_risk')])
        self.assertEqual(open_now[0]['context']['job_id'], 'JOB_9921')
        self.assertEqual(self.store().alerts(), [])  # everything arrived, every alert cleared

    def test_older_decision_revisions_and_invalid_events_are_dropped(self):
        s = self.store()
        old = deepcopy(next(o for o in self.out if o['event_type'] == 'route_costs' and o['job_id'] == 'JOB_9921'))
        self.assertFalse(s.apply(old))
        self.assertEqual(s.dropped['older_route_costs'], 1)
        bad = deepcopy(old)
        bad['payload']['recommended_route_id'] = 'R_MISSING'
        self.assertFalse(s.apply(bad))
        self.assertEqual(s.dropped['invalid_route_costs'], 1)

    def test_metrics_and_driver_job(self):
        mid = [o for o in self.out if o['event_time'] < '2026-11-29T00:03:00.000Z']
        s = self.store(mid)
        m = s.metrics()
        self.assertEqual((m['deliveries_at_risk'], m['open_alerts']), (1, 1))
        self.assertIsNone(m['maintenance_alerts'])
        self.assertEqual(s.driver_job('TRUCK_001')['job_id'], 'JOB_9921')
        self.assertIsNone(s.driver_job('NOPE'))

    def test_reader_consumes_the_decisions_topic_from_the_start(self):
        env = {**ENV, 'KAFKA_DECISIONS_TOPIC': 't_-decisions'}
        store, holder = Store(), {}

        class Three(FakeConsumer):
            def list_topics(self, timeout=None):
                part = type('T', (), {'error': None, 'partitions': {0: object()}})()
                return type('M', (), {'topics': {env[k]: part for k in ('KAFKA_RQI_TOPIC', 'KAFKA_MATCHED_TOPIC', 'KAFKA_DECISIONS_TOPIC')}})()

        reader = KafkaReader(store, env, consumer_factory=lambda cfg: holder.setdefault(
            'c', Three(reader, [Msg(next(o for o in self.out if o['event_type'] == 'route_costs'))], low=3, high=500000)))
        reader.run()
        starts = {p.topic: p.offset for p in holder['c'].assigned}
        self.assertEqual(starts['t_-decisions'], 3)  # full retained history, not a tail
        self.assertTrue(store.decisions_configured)
        self.assertEqual(store.applied['route_costs'], 1)


if __name__ == '__main__':
    unittest.main()
