"""Exercise real source -> normalization -> matching -> scoring -> decision feedback."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import Mock, patch

from adapters.condense.match_worker import load_bundle
from adapters.condense.score_worker import load_parameters
from adapters.condense.decision_worker import load_planner
from adapters.condense.worker import normalize
from core.matching import DirectedMatcher
from core.scoring import PassBuilder, SegmentScorer
from sim.publish import publish_cycle
from sim.reroute import DecisionReader

ROOT = Path(__file__).parents[1]
NOW = '2026-11-29T00:00:00.000Z'


class ReroutingTests(unittest.TestCase):
    def test_fourth_truck_follows_real_recommendation_and_completes_detour_job(self):
        self.verify_rerouting(delay_scores=False)

    def test_scores_arriving_while_fourth_truck_waits_trigger_rerouting(self):
        self.verify_rerouting(delay_scores=True)

    def verify_rerouting(self, delay_scores):
        refs, config = load_bundle()
        matcher = DirectedMatcher(refs, config)
        passes = PassBuilder(refs, load_parameters())
        scorer = SegmentScorer(refs, load_parameters())
        planner = load_planner({'ROAD_QI_ROUTING_PROFILE': 'proposed-dev'})
        source, matched, outputs = [], [], []
        latest = {}
        pending_scores = []

        def decisions(event):
            for output in planner.handle(event, NOW):
                outputs.append(output)
                if output['event_type'] == 'route_costs':
                    latest[output['asset_id']] = output

        def evidence(event):
            for output in scorer.handle(event, NOW):
                if delay_scores:
                    pending_scores.append(output)
                else:
                    decisions(output)

        def send(producer, topic, event, key, stop, **kwargs):
            if topic == 'raw':
                source.append(deepcopy(event))
                result = matcher.match(normalize(event), NOW)
                matched.append(result)
                decisions(result)
                for observation in passes.handle(result, NOW):
                    evidence(observation)
            elif topic == 'evidence':
                evidence(event)

        class Feedback:
            def choose(self, run_id, at_time, stop):
                for score in pending_scores:
                    decisions(score)
                pending_scores.clear()
                result = latest['TRUCK_004']
                if result['payload']['recommended_route_id'] != 'R_B':
                    raise AssertionError(result['payload'])
                return result['payload']['recommended_route_id']

        scenario = json.loads((ROOT / 'sim/scenarios/highway.four-trucks.json').read_text())
        publish_cycle(scenario, None, 'raw', 'clock', 'reroute-proof',
                      datetime(2026, 11, 29, tzinfo=timezone.utc), 42, 1e9, Event(),
                      now=lambda: NOW, send=send, evidence_topic='evidence', route_reader=Feedback())
        recommendation = next(o for o in outputs if o['event_type'] == 'route_costs'
                              and o['asset_id'] == 'TRUCK_004'
                              and o['payload']['recommended_route_id'] == 'R_B')
        reader = DecisionReader.__new__(DecisionReader)
        reader.consumer = Mock()
        record = lambda event: Mock(value=lambda: json.dumps(event).encode(), error=lambda: None)
        reader.consumer.poll.side_effect = [record(recommendation), None]
        self.assertEqual(reader.choose('reroute-proof', recommendation['event_time'], Event()), 'R_B')
        superseded = deepcopy(recommendation)
        superseded['revision'] += 1
        superseded['payload']['recommended_route_id'] = 'R_A'
        reader.consumer.poll.side_effect = [record(recommendation), record(superseded), None]
        with patch('sim.reroute.time.monotonic', side_effect=[0, 0, 0, 0, 31]), \
                self.assertRaisesRegex(RuntimeError, 'recommendation_timeout'):
            reader.choose('reroute-proof', recommendation['event_time'], Event())
        reader.consumer.poll.side_effect = [record(recommendation), None]
        with patch('sim.reroute.time.monotonic', side_effect=[0, 0, 0, 31]), \
                self.assertRaisesRegex(RuntimeError, 'recommendation_timeout'):
            reader.choose('different-run', recommendation['event_time'], Event())
        roads = {m['payload']['segment_id'] for m in matched if m['asset_id'] == 'TRUCK_004'
                 and m['payload']['match_status'] == 'matched'}
        self.assertTrue({'DETOUR_1', 'DETOUR_2', 'DETOUR_3', 'HW_RECOVERY'} <= roads, roads)
        self.assertNotIn('HW_SLOW', roads)
        final = latest['TRUCK_004']
        self.assertEqual(final['payload']['job']['planned_route_id'], 'R_B')
        self.assertEqual(final['payload']['job']['status'], 'completed')
        self.assertIn('Route changed', next(o['payload']['reason_summary'] for o in outputs
                                          if o['asset_id'] == 'TRUCK_004' and o['event_type'] == 'route_costs'
                                          and 'Route changed' in o['payload']['reason_summary']))
        for asset in {'TRUCK_001', 'TRUCK_002', 'TRUCK_003', 'TRUCK_004'}:
            stamps = [e['event_time'] for e in source if e['asset_id'] == asset]
            self.assertEqual(stamps, sorted(set(stamps)))

    def test_rerouting_requires_decision_feedback(self):
        scenario = json.loads((ROOT / 'sim/scenarios/highway.four-trucks.json').read_text())
        with self.assertRaisesRegex(ValueError, 'decisions_reader_required'):
            publish_cycle(scenario, None, 'raw', 'clock', 'no-reader',
                          datetime(2026, 11, 29, tzinfo=timezone.utc), 42, 1e9, Event())
