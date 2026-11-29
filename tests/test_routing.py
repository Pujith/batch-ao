"""Route cost and SLA engine: deterministic core, driven by real offline pipeline output."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from core.contracts import validate
from core.events import utc_text
from core.routing import RoutePlanner, build_job_event, check_config, dt, lengths_from
from core.scoring import SegmentScorer
from tests import test_scoring

ROOT = Path(__file__).parents[1]
NOW = test_scoring.NOW
START = datetime(2026, 11, 29, tzinfo=timezone.utc)
RUN = 'score-proof'
JOBS = json.loads((ROOT / 'config/jobs.dev.json').read_text())


def make_job(template, first, event_time, revision=1, status='active'):
    """A job whose window counts from the vehicle's first matched position, as the planner installs it."""
    return build_job_event(template, JOBS['routes'], RUN, template['asset_id'], first['trip_id'], dt(first['event_time']),
                           event_time, NOW, revision, status)


def params():
    return json.loads((ROOT / 'config/routing.dev.json').read_text())


def planner(jobs_config=None, **override):
    p = params()
    p.update(override)
    refs = json.loads((ROOT / 'config/reference-segments.dev.json').read_text())
    net = json.loads((ROOT / 'config/route-network.dev.json').read_text())
    return RoutePlanner(lengths_from(refs, net), p, jobs_config)


def order(events):
    return sorted(events, key=lambda e: (e['event_time'], e['event_type'] != 'delivery_job'))


class RoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_scoring.ScoringTests.setUpClass.__func__(cls)
        scorer, cls.rqi = SegmentScorer(cls.refs, cls.c), []
        for e in cls.evidence:
            cls.rqi.extend(scorer.handle(e, NOW))
        cls.first = {}
        for m in cls.matched:
            if m['payload']['match_status'] == 'matched':
                cls.first.setdefault(m['asset_id'], m)
        cls.jobs = [make_job(t, cls.first[t['asset_id']], utc_text(START)) for t in JOBS['jobs']]
        cls.events = order(cls.jobs + cls.rqi + cls.matched)
        cls.out = cls.run_all(planner(), cls.events)

    @staticmethod
    def run_all(pl, events):
        out = []
        for e in events:
            out.extend(pl.handle(e, NOW))
        return out

    def routes_for(self, job_id):
        return [o for o in self.out if o['event_type'] == 'route_costs' and o['job_id'] == job_id]

    def alerts_for(self, job_id):
        return [o for o in self.out if o['event_type'] == 'alert' and o['job_id'] == job_id]

    def test_all_outputs_are_valid_contracts(self):
        self.assertTrue(self.out)
        for o in self.out:
            validate(o, o['event_type'])

    def test_replay_reproduces_identical_ids_revisions_and_content(self):
        again = self.run_all(planner(), self.events)
        self.assertEqual([(o['event_id'], o['revision'], o['payload']) for o in self.out],
                         [(o['event_id'], o['revision'], o['payload']) for o in again])
        for key in {(o['job_id'], o['event_type']) for o in self.out}:
            revs = [o['revision'] for o in self.out if (o['job_id'], o['event_type']) == key]
            self.assertEqual(revs, sorted(set(revs)))  # strictly increasing per entity

    def test_slow_stretch_makes_first_truck_late_then_arrival_closes_the_alert(self):
        alerts = self.alerts_for('JOB_9921')
        self.assertEqual([(a['payload']['status'], a['payload']['severity']) for a in alerts], [('open', 'critical'), ('cleared', 'info')])
        self.assertEqual(alerts[0]['payload']['alert_id'], alerts[1]['payload']['alert_id'])
        self.assertIn('miss its window', alerts[0]['payload']['message'])
        self.assertIn('arrived', alerts[1]['payload']['message'])
        late = [r for r in self.routes_for('JOB_9921') if r['payload']['sla']['status'] == 'late']
        self.assertTrue(late)
        self.assertGreater(late[0]['payload']['sla']['delay_estimate_s'], 0)

    def test_arrival_publishes_the_delivery_outcome_once(self):
        for job_id, outcome in (('JOB_9921', 'late'), ('JOB_9922', 'on_track')):
            final = [r for r in self.routes_for(job_id) if r['payload']['job']['status'] == 'completed']
            self.assertEqual(len(final), 1)
            sla = final[0]['payload']['sla']
            self.assertEqual(sla['status'], outcome)
            self.assertEqual((final[0]['payload']['recommended_route_id'], final[0]['payload']['routes']), (None, []))
            self.assertEqual(sla['delay_estimate_s'] > 0, outcome == 'late')
            self.assertEqual(self.routes_for(job_id)[-1], final[0])  # nothing after arrival

    def test_hardcoded_jobs_start_with_each_vehicle_and_match_explicit_job_events(self):
        auto = planner(JOBS)
        events = [e for e in self.events if e['event_type'] != 'delivery_job']  # no job events at all
        out = self.run_all(auto, events)
        self.assertEqual(auto.counts['jobs_installed'], 3)
        self.assertEqual({(o['event_type'], o['job_id']) for o in out}, {(o['event_type'], o['job_id']) for o in self.out})
        self.assertEqual([(o['event_type'], o['job_id'], o['revision'], o['payload']) for o in out],
                         [(o['event_type'], o['job_id'], o['revision'], o['payload']) for o in self.out])
        starts = {o['job_id']: o['payload']['job']['delivery_window_end'] for o in out if o['event_type'] == 'route_costs'}
        for tpl in JOBS['jobs']:  # window end = the vehicle's own departure plus its offset
            expect = dt(self.first[tpl['asset_id']]['event_time']).timestamp() + tpl['window_end_offset_s']
            self.assertAlmostEqual(dt(starts[tpl['job_id']]).timestamp(), expect, delta=0.001)

    def test_a_finished_hardcoded_job_is_not_installed_again(self):
        auto = planner(JOBS)
        self.run_all(auto, [e for e in self.events if e['event_type'] != 'delivery_job'])
        before = dict(auto.counts)
        later = deepcopy(self.matched[-1])
        later['event_time'] = later['timestamp'] = '2026-11-29T01:00:00.000Z'
        later['event_id'] = 'after-the-run'
        auto.handle(later, NOW)
        self.assertEqual(auto.counts['jobs_installed'], before['jobs_installed'])

    def test_loose_window_never_alerts(self):
        self.assertEqual(self.alerts_for('JOB_9922'), [])
        self.assertTrue(all(r['payload']['sla']['status'] == 'on_track' for r in self.routes_for('JOB_9922')))

    def test_vehicle_already_on_the_slow_stretch_has_only_the_route_that_contains_it(self):
        on_slow = [r for r in self.routes_for('JOB_9921') if r['payload']['current']['segment_id'] == 'HW_SLOW']
        self.assertTrue(on_slow)
        for r in on_slow:
            self.assertEqual([x['route_id'] for x in r['payload']['routes']], ['R_A'])
            self.assertIn('Only one candidate route', r['payload']['reason_summary'])

    def test_live_speed_is_used_for_current_segment_and_prior_is_flagged(self):
        first = self.routes_for('JOB_9921')[0]['payload']
        a = next(r for r in first['routes'] if r['route_id'] == 'R_A')
        self.assertEqual(a['legs'][0]['speed_source'], 'live_vehicle_speed')
        self.assertEqual(a['legs'][1]['speed_source'], 'free_flow_prior')
        self.assertTrue(any('free-flow prior' in x for x in a['assumptions']))
        self.assertIsNone(a['confidence'])
        self.assertEqual(a['confidence_reason'], 'no_fresh_road_quality_evidence')

    def at_fork(self, mutate=None, asset='TRUCK_003'):
        """Final RQI first (HW_SLOW poor and fresh), then the job, then one position before the fork."""
        pl = planner()
        latest = {}
        for e in self.rqi:
            latest[(e['segment_id'], e['direction_id'])] = e
        poor = latest[('HW_SLOW', 'east')]
        self.assertEqual(poor['payload']['class'], 'poor')
        out = []
        for e in latest.values():
            out.extend(pl.handle(e, NOW))
        job = next(j for j in self.jobs if j['asset_id'] == asset)
        pos = next(m for m in self.matched if m['asset_id'] == asset)
        pos = deepcopy(pos)
        pos['event_time'] = pos['timestamp'] = poor['event_time']
        pos['event_id'] = 'fork-position'
        if mutate:
            mutate(pos)
        out.extend(pl.handle(job, NOW))
        out.extend(pl.handle(pos, NOW))
        return pl, [o for o in out if o['event_type'] == 'route_costs']

    def test_observed_poor_stretch_makes_the_detour_win_with_low_confidence_note(self):
        _, rc = self.at_fork()
        p = rc[-1]['payload']
        by = {r['route_id']: r for r in p['routes']}
        slow = next(l for l in by['R_A']['legs'] if l['segment_id'] == 'HW_SLOW')
        self.assertEqual((slow['class'], slow['speed_source']), ('poor', 'observed_moving_speed'))
        self.assertAlmostEqual(slow['expected_speed_kmh'], 25, delta=4)
        self.assertEqual(by['R_A']['poor_km'], 2.0)
        self.assertEqual(p['recommended_route_id'], 'R_B')
        self.assertGreater(by['R_B']['unknown_distance_km'], 2.0)
        self.assertIn('unknown road', p['reason_summary'])
        self.assertIn('low confidence', p['reason_summary'])
        self.assertIsNone(by['R_B']['wear_cost_currency'])
        self.assertGreater(by['R_A']['normalized_cost_components']['road_quality'], by['R_B']['normalized_cost_components']['road_quality'])

    def test_off_route_vehicle_gets_no_recommendation_with_a_reason(self):
        def off(pos):
            pos['payload']['segment_id'] = 'CITY_A'
        _, rc = self.at_fork(off)
        p = rc[-1]['payload']
        self.assertEqual((p['routes'], p['recommended_route_id'], p['sla']['status']), ([], None, 'unknown'))
        self.assertIn('not on any candidate route', p['reason_summary'])

    def test_stopped_vehicle_uses_a_positive_fallback_never_zero_speed(self):
        def stop(pos):
            pos['source_position']['speed_kmh'] = 0.0
        _, rc = self.at_fork(stop)
        for r in rc[-1]['payload']['routes']:
            self.assertTrue(all(l['expected_speed_kmh'] > 0 for l in r['legs']))
            self.assertTrue(any('vehicle is stopped' in a for a in r['assumptions']))

    def test_expired_evidence_is_treated_as_unknown_not_used(self):
        pl, _ = self.at_fork()
        later = deepcopy(next(m for m in self.matched if m['asset_id'] == 'TRUCK_003'))
        later['event_time'] = later['timestamp'] = '2026-11-29T05:00:00.000Z'  # beyond expires_at
        later['event_id'] = 'late-position'
        out = [o for o in pl.handle(later, NOW) if o['event_type'] == 'route_costs']
        self.assertTrue(out)
        for leg in out[-1]['payload']['routes'][0]['legs'][1:]:
            self.assertEqual((leg['class'], leg['speed_source']), ('unknown', 'free_flow_prior'))

    def test_rebuild_publishes_nothing_then_the_next_position_does(self):
        pl = planner()
        rebuild = [e for e in self.events if e['event_time'] < '2026-11-29T00:01:00.000Z']
        self.assertEqual([o for e in rebuild for o in pl.handle(e, NOW, emit=False)], [])
        nxt = next(e for e in self.events if e['event_type'] == 'matched_position' and e['event_time'] > '2026-11-29T00:01:00.000Z')
        self.assertTrue(pl.handle(nxt, NOW))

    def test_unmatched_older_and_invalid_inputs_are_ignored_or_rejected(self):
        pl = planner()
        un = next(m for m in self.matched if m['payload']['match_status'] != 'matched')
        self.assertEqual(pl.handle(un, NOW), [])
        self.assertEqual(pl.counts['unmatched_position'], 1)
        with self.assertRaises(ValueError):
            pl.handle({'event_type': 'sim_control'}, NOW)
        bad = deepcopy(self.jobs[0])
        bad['payload']['planned_route_id'] = 'NOPE'
        with self.assertRaises(ValueError):
            pl.handle(bad, NOW)

    def test_completed_job_closes_its_open_alert_once(self):
        pl = planner()
        out = []
        for e in self.events:
            out.extend(pl.handle(e, NOW))
            if e['event_type'] == 'matched_position' and any(o['event_type'] == 'alert' and o['job_id'] == 'JOB_9921' for o in out):
                break
        done = make_job(JOBS['jobs'][0], self.first['TRUCK_001'], utc_text(START + timedelta(seconds=60)), 9, 'completed')
        closed = pl.handle(done, NOW)
        self.assertEqual([o['event_type'] for o in closed], ['route_costs', 'alert'])
        self.assertEqual(closed[0]['payload']['job']['status'], 'completed')
        self.assertEqual(closed[0]['payload']['routes'], [])
        self.assertEqual(closed[1]['payload']['status'], 'cleared')
        self.assertEqual(pl.handle(done, NOW), [])

    def test_future_rqi_does_not_skip_positions_or_inflate_arrival(self):
        pl = planner(JOBS)
        # Reproduce the broker ordering: the final score arrives before the
        # position stream catches up. The road score must not move vehicle time.
        future = deepcopy(self.rqi[-1])
        future['event_time'] = utc_text(START + timedelta(hours=1))
        pl.handle(future, NOW)
        positions = [m for m in self.matched if m['asset_id'] == 'TRUCK_001']
        outputs = self.run_all(pl, positions)
        routes = [o for o in outputs if o['event_type'] == 'route_costs']
        self.assertGreater(len(routes), 10)
        final = next(o for o in routes if o['payload']['job']['status'] == 'completed')
        arrival = next(m for m in positions if m['payload']['segment_id'] == 'HW_RECOVERY'
                       and pl.lengths[('HW_RECOVERY', 'east')] - m['payload']['along_segment_m'] <= 30)
        self.assertEqual(final['payload']['sla']['projected_arrival'], arrival['event_time'])
        delay = (dt(arrival['event_time']) - dt(final['payload']['sla']['window_end'])).total_seconds()
        self.assertEqual(final['payload']['sla']['delay_estimate_s'], round(max(0, delay)))
        self.assertEqual(pl.counts['no_current_position'], 0)
        self.assertIsNone(pl._observed(RUN, future['segment_id'], future['direction_id'], START))

    def test_other_vehicle_clock_does_not_change_arrival(self):
        pl = planner(JOBS)
        ahead = deepcopy(self.first['TRUCK_003'])
        ahead['event_time'] = ahead['timestamp'] = utc_text(START + timedelta(hours=1))
        pl.handle(ahead, NOW)
        outputs = self.run_all(pl, [m for m in self.matched if m['asset_id'] == 'TRUCK_001'])
        final = next(o for o in outputs if o['event_type'] == 'route_costs'
                     and o['payload']['job']['status'] == 'completed')
        self.assertLess(dt(final['event_time']), dt(ahead['event_time']))
        self.assertEqual(pl.counts['no_current_position'], 0)

    def test_parameter_guards(self):
        with self.assertRaises(ValueError) as ctx:
            check_config(json.loads((ROOT / 'config/routing.json').read_text()))
        self.assertIn('not_ratified', str(ctx.exception))
        bad = params()
        bad['free_flow_prior_kmh']['heavy'] = 0
        with self.assertRaises(ValueError):
            check_config(bad)


class ContractTests(unittest.TestCase):
    def test_new_fixtures_validate_and_bad_recommendations_are_rejected(self):
        for kind in ('delivery_job', 'route_costs', 'alert'):
            validate(json.loads((ROOT / 'fixtures/valid' / f'{kind}.json').read_text()), kind)
        rc = json.loads((ROOT / 'fixtures/valid/route_costs.json').read_text())
        rc['payload']['recommended_route_id'] = 'R_MISSING'
        with self.assertRaises(ValueError):
            validate(rc, 'route_costs')
        rc['payload']['recommended_route_id'] = None
        rc['payload']['reason_summary'] = ''
        with self.assertRaises(ValueError):
            validate(rc, 'route_costs')
        job = json.loads((ROOT / 'fixtures/valid/delivery_job.json').read_text())
        job['payload']['delivery_window_start'] = job['payload']['delivery_window_end']
        with self.assertRaises(ValueError):
            validate(job, 'delivery_job')


if __name__ == '__main__':
    unittest.main()
