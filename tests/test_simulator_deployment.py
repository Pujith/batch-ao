"""Deployment entrypoint and headless authentication regression checks."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from adapters.condense.app import main
from sim import publish


class SimulatorDeploymentTests(unittest.TestCase):
    def test_simulate_stage_launches_publisher(self):
        with patch.dict(os.environ, {'ROAD_QI_STAGE': 'simulate'}), patch.object(publish, 'main') as run:
            main()
        run.assert_called_once_with()

    def test_headless_missing_password_reports_configuration_error(self):
        env = {'KAFKA_BOOTSTRAP_SERVERS': 'example:9093', 'KAFKA_SECURITY_PROTOCOL': 'SASL_PLAINTEXT',
               'KAFKA_TOPIC_PREFIX': 't_', 'KAFKA_INPUT_TOPIC': 't_positions',
               'KAFKA_CONTROL_TOPIC': 't_control', 'KAFKA_SASL_MECHANISM': 'SCRAM-SHA-512',
               'KAFKA_SASL_USERNAME': 'test'}
        with patch.dict(os.environ, env, clear=True), patch('sys.argv', ['publisher']), \
                patch('sys.stdin.isatty', return_value=False), patch('getpass.getpass') as prompt, \
                self.assertLogs(publish.LOG, level='ERROR') as logs, self.assertRaises(SystemExit):
            publish.main()
        prompt.assert_not_called()
        self.assertIn('KAFKA_SASL_PASSWORD', ' '.join(logs.output))

    def test_template_has_short_descriptions_and_source_topics(self):
        root = Path(__file__).parents[1]
        rows = json.loads((root / 'deploy/condense/road-qi-simulator-variables.json').read_text())
        values = {r['env_name']: r['default_value'] for r in rows}
        self.assertEqual(values['ROAD_QI_STAGE'], 'simulate')
        self.assertEqual(values['KAFKA_INPUT_TOPIC'], 'batch-ao_-positions')
        self.assertEqual(values['KAFKA_EVIDENCE_TOPIC'], 'batch-ao_-road-evidence-v2')
        self.assertEqual(values['KAFKA_SASL_PASSWORD'], '')
        self.assertTrue(all(len(r['about_variable']) < 45 for r in rows))

    def test_four_trucks_overlap_and_each_gets_a_delivery_job(self):
        from adapters.condense.decision_worker import load_planner
        from sim.generate import positions
        from tests.test_scoring import NOW
        root = Path(__file__).parents[1]
        scenario = json.loads((root / 'sim/scenarios/highway.four-trucks.json').read_text())
        events = list(positions(scenario, 42, 'four-truck-test', NOW))
        first, last = {}, {}
        for event in events:
            first.setdefault(event['asset_id'], event)
            last[event['asset_id']] = event
        self.assertEqual(set(first), {'TRUCK_001', 'TRUCK_002', 'TRUCK_003', 'TRUCK_004'})
        self.assertLess(max(e['event_time'] for e in first.values()),
                        min(e['event_time'] for e in last.values()))
        planner = load_planner({'ROAD_QI_ROUTING_PROFILE': 'proposed-dev'})
        for asset, position in first.items():
            planner._install_jobs('four-truck-test', position, NOW)
        self.assertEqual(planner.counts['jobs_installed'], 4)
        self.assertEqual(planner.jobs[('four-truck-test', 'JOB_9924')]['asset_id'], 'TRUCK_004')
