"""Phase 1 end to end without a broker: real pipeline output -> BFF (replay source) -> HTTP API.

Skipped when FastAPI is not installed (it is an API-only dependency). Run with:
  uv run --no-project --python 3.12 --with-requirements requirements.txt \
    --with-requirements api/requirements.txt --with httpx python -m unittest tests.test_bff_api
"""
from copy import deepcopy
import importlib
import json
import os
import tempfile
import unittest

try:
    from fastapi.testclient import TestClient
    HAVE_API = True
except ImportError:  # pragma: no cover
    HAVE_API = False

from core.scoring import SegmentScorer
from tests import test_routing, test_scoring


@unittest.skipUnless(HAVE_API, 'fastapi/httpx not installed')
class BffApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_scoring.ScoringTests.setUpClass.__func__(cls)
        scorer, rqi = SegmentScorer(cls.refs, cls.c), []
        for e in cls.evidence:
            rqi.extend(scorer.handle(e, test_scoring.NOW))
        cls.tmp = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
        for e in rqi + cls.matched:
            cls.tmp.write(json.dumps(e) + '\n')
        cls.tmp.close()
        cls.env = {k: os.environ.get(k) for k in ('BFF_SOURCE', 'BFF_REPLAY_FILE', 'BFF_CORS_ORIGINS')}
        os.environ.update(BFF_SOURCE='kafka', BFF_REPLAY_FILE=cls.tmp.name, BFF_CORS_ORIGINS='https://web.example.app/')
        import api.main as main
        cls.main = importlib.reload(main)
        cls.client = TestClient(cls.main.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        os.unlink(cls.tmp.name)
        for k, v in cls.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        importlib.reload(cls.main)

    def test_health_and_labels(self):
        h = self.client.get('/healthz').json()
        self.assertEqual((h['status'], h['kafka_connected']), ('ok', True))
        meta = self.client.get('/api/meta').json()
        self.assertEqual(meta['source'], 'replay')
        caps = meta['capabilities']
        self.assertFalse(any(caps[k] for k in ('hazards', 'alerts', 'routes', 'jobs', 'health', 'idle')))
        self.assertTrue(caps['pipeline'])
        self.assertIn('PROPOSED', meta['note'])

    def test_segments_show_poor_good_and_unknown(self):
        segs = {s['segment_id']: s['rqi'] for s in self.client.get('/api/segments').json()['segments']}
        self.assertEqual((segs['HW_SLOW']['class'], segs['HW_SLOW']['freshness']), ('poor', 'fresh'))
        self.assertEqual(segs['HW_APPROACH']['class'], 'unknown')
        self.assertIsNone(segs['HW_APPROACH']['rqi'])
        self.assertEqual(self.client.get('/api/segments/HW_SLOW').status_code, 200)
        self.assertEqual(self.client.get('/api/segments/NOPE').status_code, 404)

    def test_metrics_report_unavailable_stages_as_null(self):
        m = self.client.get('/api/metrics').json()
        self.assertEqual(m['poor_segments'], 1)
        self.assertIsNone(m['active_hazards'])
        self.assertIsNone(m['open_alerts'])
        self.assertEqual(self.client.get('/api/hazards').json()['hazards'], [])
        self.assertEqual(self.client.get('/api/alerts').json()['alerts'], [])

    def test_vehicle_and_driver_views(self):
        vs = self.client.get('/api/vehicles').json()['vehicles']
        self.assertTrue(vs)
        me = self.client.get('/api/driver/me', params={'vehicle': vs[0]['asset_id']}).json()
        self.assertEqual(me['vehicle']['asset_id'], vs[0]['asset_id'])
        self.assertTrue(me['route'])
        self.assertEqual(self.client.get('/api/driver/me', params={'vehicle': 'NOPE'}).status_code, 404)

    def test_cors_allows_only_configured_origin(self):
        ok = self.client.get('/api/metrics', headers={'Origin': 'https://web.example.app'})
        self.assertEqual(ok.headers.get('access-control-allow-origin'), 'https://web.example.app')
        bad = self.client.get('/api/metrics', headers={'Origin': 'https://evil.example'})
        self.assertNotIn('access-control-allow-origin', bad.headers)


@unittest.skipUnless(HAVE_API, 'fastapi/httpx not installed')
class BffApiDecisionTests(unittest.TestCase):
    """Phase 2 from real planner output through the HTTP API (replay source, no broker)."""

    @classmethod
    def setUpClass(cls):
        cls.run_all = staticmethod(test_routing.RoutingTests.run_all)
        test_routing.RoutingTests.setUpClass.__func__(cls)
        cls.tmp = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
        # a mid-run snapshot (first three minutes): JOB_9921 late and alerting, others still driving
        keep = [e for e in cls.rqi + cls.matched + cls.out if e['event_time'] < '2026-11-29T00:03:00.000Z']
        for e in cls.rqi + keep:
            cls.tmp.write(json.dumps(e) + '\n')
        cls.tmp.close()
        cls.env = {k: os.environ.get(k) for k in ('BFF_SOURCE', 'BFF_REPLAY_FILE')}
        os.environ.update(BFF_SOURCE='kafka', BFF_REPLAY_FILE=cls.tmp.name)
        import api.main as main
        cls.main = importlib.reload(main)
        cls.client = TestClient(cls.main.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        os.unlink(cls.tmp.name)
        for k, v in cls.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        importlib.reload(cls.main)

    def test_jobs_routes_and_capabilities_are_real(self):
        d = self.client.get('/api/jobs').json()
        self.assertTrue(d['available'])
        self.assertTrue(all(d['meta']['capabilities'][k] for k in ('routes', 'jobs', 'alerts')))
        self.assertFalse(d['meta']['capabilities']['hazards'])
        by = {j['job_id']: j for j in d['jobs']}
        self.assertEqual(by['JOB_9921']['sla_status'], 'late')
        self.assertEqual(by['JOB_9921']['recommended_route_id'], 'R_A')
        r = self.client.get('/api/jobs/JOB_9921/routes').json()
        self.assertEqual(r['recommended_route_id'], 'R_A')
        self.assertTrue(r['routes'][0]['legs'])
        self.assertEqual(self.client.get('/api/jobs/NOPE').status_code, 404)
        self.assertEqual(self.client.get('/api/jobs/NOPE/routes').status_code, 404)

    def test_alert_feed_metrics_and_driver_views(self):
        alerts = self.client.get('/api/alerts').json()['alerts']
        self.assertEqual([(a['asset_id'], a['severity']) for a in alerts], [('TRUCK_001', 'critical')])
        m = self.client.get('/api/metrics').json()
        self.assertEqual((m['deliveries_at_risk'], m['open_alerts']), (1, 1))
        self.assertIsNone(m['active_hazards'])
        job = self.client.get('/api/driver/job', params={'vehicle': 'TRUCK_001'}).json()
        self.assertTrue(job['available'])
        self.assertEqual(job['job']['job_id'], 'JOB_9921')
        mine = self.client.get('/api/driver/alerts', params={'vehicle': 'TRUCK_001'}).json()['alerts']
        self.assertEqual(len(mine), 1)
        self.assertEqual(self.client.get('/api/driver/alerts', params={'vehicle': 'TRUCK_002'}).json()['alerts'], [])


if __name__ == '__main__':
    unittest.main()
