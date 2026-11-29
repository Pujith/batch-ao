"""Phase 2 and 3 views in mock mode, and their honest 'not deployed' answers in Kafka mode.

Skipped when FastAPI is not installed. Run with:
  uv run --no-project --python 3.12 --with-requirements requirements.txt \
    --with-requirements api/requirements.txt --with httpx python -m unittest tests.test_bff_mock_api
"""
import importlib
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
    HAVE_API = True
except ImportError:  # pragma: no cover
    HAVE_API = False


def load_app(source: str, **extra):
    os.environ.update(BFF_SOURCE=source, **extra)
    import api.main as main
    return importlib.reload(main)


@unittest.skipUnless(HAVE_API, 'fastapi/httpx not installed')
class BackendHostingTests(unittest.TestCase):
    def test_without_frontend_build_root_and_api_respond(self):
        with patch.object(Path, 'is_dir', return_value=False):
            main = load_app('mock')
        try:
            with TestClient(main.app) as client:
                self.assertEqual(client.get('/').json()['service'], 'Road-QI API')
                self.assertEqual(client.head('/').status_code, 200)
                self.assertEqual(client.get('/healthz').status_code, 200)
                self.assertEqual(client.get('/api/meta').status_code, 200)
        finally:
            importlib.reload(main)

    def test_with_frontend_build_serves_html_and_preserves_api(self):
        from fastapi.staticfiles import StaticFiles
        with TemporaryDirectory() as directory:
            Path(directory, 'index.html').write_text('<html>Road-QI dashboard</html>')
            with patch.object(Path, 'is_dir', return_value=True), patch(
                'fastapi.staticfiles.StaticFiles',
                side_effect=lambda **kwargs: StaticFiles(directory=directory, html=True),
            ):
                main = load_app('mock')
            try:
                with TestClient(main.app) as client:
                    self.assertIn('Road-QI dashboard', client.get('/').text)
                    self.assertEqual(client.get('/api/meta').status_code, 200)
            finally:
                importlib.reload(main)


@unittest.skipUnless(HAVE_API, 'fastapi/httpx not installed')
class DefaultCorsTests(unittest.TestCase):
    def test_production_web_origin_is_allowed_when_cors_env_is_unset(self):
        keys = ('BFF_SOURCE', 'BFF_CORS_ORIGINS')
        saved = {key: os.environ.get(key) for key in keys}
        os.environ.pop('BFF_CORS_ORIGINS', None)
        main = load_app('mock')
        try:
            response = TestClient(main.app).get(
                '/api/meta',
                headers={'Origin': 'https://batch-ao-7khc.vercel.app'},
            )
            self.assertEqual(response.headers.get('access-control-allow-origin'), 'https://batch-ao-7khc.vercel.app')
        finally:
            for key, value in saved.items():
                os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)
            importlib.reload(main)


@unittest.skipUnless(HAVE_API, 'fastapi/httpx not installed')
class MockPhase23Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = {k: os.environ.get(k) for k in ('BFF_SOURCE', 'BFF_REPLAY_FILE')}
        os.environ.pop('BFF_REPLAY_FILE', None)
        cls.main = load_app('mock')
        cls.client = TestClient(cls.main.app)

    @classmethod
    def tearDownClass(cls):
        for k, v in cls.saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        importlib.reload(cls.main)

    def test_jobs_have_each_sla_state_and_costed_routes(self):
        d = self.client.get('/api/jobs').json()
        self.assertTrue(d['available'])
        by = {j['job_id']: j for j in d['jobs']}
        self.assertEqual(by['JOB_9920']['sla_status'], 'at_risk')
        self.assertEqual(by['JOB_9921']['sla_status'], 'late')
        self.assertEqual(by['JOB_9922']['sla_status'], 'on_track')
        for j in d['jobs']:
            self.assertEqual(j['recommended_route_id'], j['routes'][0]['route_id'])  # sorted by cost
            for r in j['routes']:
                self.assertEqual(r['eta_min'], round(r['eta_s'] / 60, 1))
                self.assertGreater(r['eta_s'], 0)
                self.assertIsNone(r['wear_cost_currency'])  # wear is never called currency without a rate
                self.assertTrue(r['assumptions'])

    def test_poor_road_route_loses_to_detour_when_both_are_possible(self):
        job = next(j for j in self.client.get('/api/jobs').json()['jobs'] if j['job_id'] == 'JOB_9921')
        ids = [r['route_id'] for r in job['routes']]
        if len(ids) == 2:  # vehicle before the fork
            self.assertEqual(job['recommended_route_id'], 'R_B')
            a = next(r for r in job['routes'] if r['route_id'] == 'R_A')
            self.assertEqual(a['poor_km'], 2.0)
            self.assertIn('earlier', job['reason_summary'])
        else:  # already committed to the slow stretch
            self.assertEqual(ids, ['R_A'])

    def test_job_routes_endpoint_and_404(self):
        self.assertEqual(self.client.get('/api/jobs/JOB_9922/routes').status_code, 200)
        self.assertEqual(self.client.get('/api/jobs/NOPE').status_code, 404)

    def test_unified_alert_feed_has_all_types_most_severe_first(self):
        alerts = self.client.get('/api/alerts').json()['alerts']
        types = {a['alert_type'] for a in alerts}
        self.assertLessEqual({'sla_risk', 'maintenance', 'idle'}, types)
        rank = {'critical': 0, 'warning': 1, 'info': 2}
        self.assertEqual([rank[a['severity']] for a in alerts], sorted(rank[a['severity']] for a in alerts))

    def test_health_reference_scenario_is_critical_with_dtc(self):
        h = self.client.get('/api/vehicles/TRUCK_001/health').json()['health']
        self.assertEqual(h['status'], 'critical')
        self.assertEqual(h['diagnostic_trouble_codes'], ['P0217'])
        self.assertEqual({b['metric'] for b in h['breaches']}, {'engine_temp_c', 'coolant_temp_c', 'brake_temp_front_c', 'transmission_temp_c'})
        self.assertEqual(self.client.get('/api/vehicles/TRUCK_002/health').json()['health']['status'], 'ok')
        self.assertEqual(self.client.get('/api/vehicles/NOPE/health').status_code, 404)
        wear = self.client.get('/api/vehicles/TRUCK_001/wear').json()['wear']
        self.assertGreater(wear['per_km_by_road_class']['poor'], wear['per_km_by_road_class']['good'])

    def test_idle_separates_expected_from_excess(self):
        rows = {r['asset_id']: r for r in self.client.get('/api/idle').json()['rows']}
        self.assertEqual(rows['VAN_021']['status'], 'excess')
        self.assertEqual(rows['VAN_021']['excess_idle_s'], rows['VAN_021']['idle_s'] - rows['VAN_021']['expected_idle_s'])
        self.assertEqual(rows['TRUCK_002']['status'], 'ok')  # some idle, but within the allowance

    def test_truth_panel_is_labelled_and_summarised(self):
        d = self.client.get('/api/ground-truth').json()
        self.assertIn('never reads', d['label'])
        s = d['summary']
        self.assertEqual(s['correct'] + s['wrong'] + s['undetected'], s['total'])

    def test_driver_views(self):
        job = self.client.get('/api/driver/job', params={'vehicle': 'VAN_021'}).json()
        self.assertEqual(job['job']['job_id'], 'JOB_9922')
        veh = self.client.get('/api/driver/vehicle', params={'vehicle': 'TRUCK_001'}).json()
        self.assertEqual(veh['health']['status'], 'critical')
        self.assertTrue(veh['alerts'])
        self.assertEqual(self.client.get('/api/driver/vehicle', params={'vehicle': 'NOPE'}).status_code, 404)

    def test_metrics_cover_new_tiles(self):
        m = self.client.get('/api/metrics').json()
        self.assertGreaterEqual(m['deliveries_at_risk'], 1)
        self.assertGreaterEqual(m['maintenance_alerts'], 1)
        self.assertEqual(m['idle_vehicles'], 1)


@unittest.skipUnless(HAVE_API, 'fastapi/httpx not installed')
class KafkaModeUnavailableTests(unittest.TestCase):
    """Without those pipeline stages the API must say so, never invent data."""

    @classmethod
    def setUpClass(cls):
        import json
        import tempfile
        cls.saved = {k: os.environ.get(k) for k in ('BFF_SOURCE', 'BFF_REPLAY_FILE')}
        cls.tmp = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
        cls.tmp.write(json.dumps({'event_type': 'sim_control'}) + '\n')  # dropped, store stays empty
        cls.tmp.close()
        cls.main = load_app('kafka', BFF_REPLAY_FILE=cls.tmp.name)
        cls.client = TestClient(cls.main.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        os.unlink(cls.tmp.name)
        for k, v in cls.saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        importlib.reload(cls.main)

    def test_unavailable_stages_return_empty_with_reason(self):
        for path, empty in (('/api/jobs', 'jobs'), ('/api/maintenance', 'alerts'), ('/api/idle', 'rows')):
            d = self.client.get(path).json()
            self.assertFalse(d['available'])
            self.assertEqual(d[empty], [])
            self.assertIn('not deployed', d['reason'])
        for path in ('/api/jobs/JOB_9920', '/api/jobs/JOB_9920/routes', '/api/vehicles/TRUCK_001/health'):
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertFalse(self.client.get('/api/driver/job').json()['available'])
        self.assertFalse(self.client.get('/api/driver/vehicle').json()['available'])

    def test_metrics_for_missing_stages_are_null(self):
        m = self.client.get('/api/metrics').json()
        for k in ('active_hazards', 'open_alerts', 'deliveries_at_risk', 'maintenance_alerts', 'idle_vehicles'):
            self.assertIsNone(m[k])

    def test_pipeline_health_reports_only_what_the_bff_sees(self):
        d = self.client.get('/api/pipeline-health').json()
        self.assertEqual(d['stages'], [])
        self.assertIn('bff', d)

    def test_demo_flag_serves_synthetic_data_per_request_only(self):
        demo = self.client.get('/api/jobs?demo=1').json()
        self.assertTrue(demo['available'])
        self.assertEqual(demo['meta']['source'], 'mock')
        self.assertGreater(len(demo['jobs']), 0)
        self.assertGreater(self.client.get('/api/metrics?demo=1').json()['vehicles_live'], 0)
        # the flag never sticks: the next request without it is live (and honestly empty) again
        live = self.client.get('/api/jobs').json()
        self.assertFalse(live['available'])
        self.assertNotEqual(live['meta']['source'], 'mock')
        self.assertEqual(self.client.get('/api/metrics').json()['vehicles_live'], 0)
        self.assertEqual(self.client.get('/api/jobs?demo=0').json()['meta']['source'], live['meta']['source'])


if __name__ == '__main__':
    unittest.main()
