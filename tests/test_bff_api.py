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
from tests import test_scoring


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


if __name__ == '__main__':
    unittest.main()
