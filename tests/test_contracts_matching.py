import copy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest
from core.contracts import ClockGuard, KINDS, validate, validator
from core.matching import DirectedMatcher, MatchConfig, angle_difference
from core.events import utc_text
from sim.generate import positions, public_segments

ROOT = Path(__file__).parents[1]
TIME = '2026-11-28T06:00:00.000Z'


class ContractsTests(unittest.TestCase):
    def test_all_committed_valid_and_invalid_fixtures(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                validator(kind)
                event = json.loads((ROOT/'fixtures/valid'/f'{kind}.json').read_text())
                validate(event, kind)
        manifest = json.loads((ROOT/'fixtures/invalid/manifest.json').read_text())
        for name, kind in manifest.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate(json.loads((ROOT/'fixtures/invalid'/name).read_text()), kind)

    def test_finite_numeric_utc_and_time_consistency(self):
        good = json.loads((ROOT/'fixtures/valid/position.json').read_text())
        for value in (True, float('nan'), float('inf'), -1):
            event = copy.deepcopy(good)
            event['payload']['speed_kmh'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate(event, 'position')
        for timestamp in ('2026-11-28', '2026-11-28T06:00:00+00:00', 'not-a-time'):
            event = copy.deepcopy(good)
            event['event_time'] = timestamp
            with self.assertRaises(ValueError):
                validate(event, 'position')
        event = copy.deepcopy(good)
        event['timestamp'] = '2026-11-28T06:00:01.000Z'
        with self.assertRaises(ValueError):
            validate(event, 'position')

    def test_clock_monotonic_and_run_isolation(self):
        event = json.loads((ROOT/'fixtures/valid/sim_control.json').read_text())
        guard = ClockGuard()
        guard.accept(event)
        with self.assertRaises(ValueError):
            guard.accept(event)
        event['sim_run_id'] = 'new-run'
        guard.accept(event)
        event['payload']['sequence'] = 1
        event['payload']['scenario_now'] = event['event_time'] = '2026-11-27T00:00:00.000Z'
        with self.assertRaises(ValueError):
            guard.accept(event)

    def test_matched_status_requires_nullable_consistency(self):
        event = json.loads((ROOT/'fixtures/valid/matched_position.json').read_text())
        event['payload']['match_status'] = 'unmatched'
        with self.assertRaises(ValueError):
            validate(event, 'matched_position')


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.config = MatchConfig(**json.loads((ROOT/'config/matching.dev.json').read_text()))
        self.prototype = json.loads((ROOT/'fixtures/valid/position.json').read_text())

    def reference(self, name, points, start=None, end=None, successors=(), direction='forward'):
        e = json.loads((ROOT/'fixtures/valid/reference_segment.json').read_text())
        e.update(segment_id=name, direction_id=direction)
        e['payload'].update(polyline=points,from_node=start or name+'-start',to_node=end or name+'-end',
                            next_segments=[dict(segment_id=n,direction_id='forward') for n in successors])
        from pyproj import Geod
        geod = Geod(ellps='WGS84')
        e['payload']['length_km'] = sum(geod.inv(a[1],a[0],b[1],b[0])[2] for a,b in zip(points,points[1:]))/1000
        return e

    def event(self, lat, lon, second=0, heading=90, speed=40, **fields):
        e = copy.deepcopy(self.prototype)
        e['event_id'] = 'position-'+str(second)
        e['timestamp'] = e['event_time'] = utc_text(datetime(2026,11,28,6,tzinfo=timezone.utc)+timedelta(seconds=second))
        e['payload'].update(latitude=lat,longitude=lon,speed_kmh=speed,heading_deg=heading,**fields)
        return e

    def run_match(self, matcher, event):
        original = copy.deepcopy(event)
        out = matcher.match(event, TIME)
        self.assertEqual(event, original)
        validate(out,'matched_position')
        return out['payload']

    def test_local_tangent_on_bent_polyline(self):
        ref=self.reference('bend',[[12,77],[12,77.001],[12.001,77.001]])
        m=DirectedMatcher([ref],self.config)
        out=self.run_match(m,self.event(12.0006,77.001,heading=0))
        self.assertEqual(out['match_status'],'matched')
        self.assertLess(angle_difference(out['local_tangent_deg'],0),.1)
        self.assertGreater(out['along_segment_m'],150)

    def test_wraparound_and_wrong_direction(self):
        self.assertEqual(angle_difference(359,1),2)
        ref=self.reference('north',[[12,77],[12.001,77]])
        self.assertEqual(self.run_match(DirectedMatcher([ref],self.config),self.event(12.0005,77,heading=359))['match_status'],'matched')
        self.assertEqual(self.run_match(DirectedMatcher([ref],self.config),self.event(12.0005,77,heading=180))['match_status'],'unmatched')

    def test_opposite_carriageway_and_parallel_ambiguity(self):
        forward=self.reference('east',[[12,77],[12,77.001]])
        backward=self.reference('west',[[12,77.001],[12,77]])
        out=self.run_match(DirectedMatcher([forward,backward],self.config),self.event(12,77.0005))
        self.assertEqual(out['segment_id'],'east')
        parallel=self.reference('parallel',[[12.00002,77],[12.00002,77.001]])
        out=self.run_match(DirectedMatcher([forward,parallel],self.config),self.event(12.00001,77.0005))
        self.assertIn('ambiguous_geometry',out['reasons'])
        self.assertIsNone(out['segment_id'])

    def test_missing_gps_fields_reduces_quality_and_explicit_failure_rejects(self):
        ref=self.reference('east',[[12,77],[12,77.001]])
        out=self.run_match(DirectedMatcher([ref],self.config),self.event(12,77.0005))
        self.assertEqual(out['gps_quality_status'],'unknown')
        self.assertLessEqual(out['match_quality'],.5)
        for fields in ({'gps_accuracy_m':100},{'fix_type':'none'},{'satellites_in_view':1}):
            out=self.run_match(DirectedMatcher([ref],self.config),self.event(12,77.0005,**fields))
            self.assertEqual(out['match_status'],'unmatched')

    def test_stationary_heading_uses_continuity(self):
        ref=self.reference('east',[[12,77],[12,77.001]])
        m=DirectedMatcher([ref],self.config)
        self.assertEqual(self.run_match(m,self.event(12,77.0005))['match_status'],'matched')
        out=self.run_match(m,self.event(12,77.0005,1,heading=None,speed=0))
        self.assertEqual(out['match_status'],'matched')
        self.assertLessEqual(out['match_quality'],.25)
        out=self.run_match(DirectedMatcher([ref],self.config),self.event(12,77.0005,heading=None,speed=0))
        self.assertEqual(out['match_status'],'unmatched')

    def chain(self):
        return [self.reference('a',[[12,77],[12,77.001]],'n0','n1',['b']),
                self.reference('b',[[12,77.001],[12,77.0011]],'n1','n2',['c']),
                self.reference('c',[[12,77.0011],[12,77.002]],'n2','n3')]

    def test_skipped_short_segment_and_hysteresis(self):
        m=DirectedMatcher(self.chain(),self.config)
        self.assertEqual(self.run_match(m,self.event(12,77.0009))['segment_id'],'a')
        out=self.run_match(m,self.event(12,77.0012,2))
        self.assertIn('switch_pending',out['reasons'])
        out=self.run_match(m,self.event(12,77.0013,3))
        self.assertEqual(out['segment_id'],'c')
        self.assertEqual(out['skipped_segments'],[dict(segment_id='b',direction_id='forward',coverage='unknown')])

    def test_boundary_jitter_does_not_invent_transition(self):
        m=DirectedMatcher(self.chain(),self.config)
        self.run_match(m,self.event(12,77.00095))
        for sec,lon in [(1,77.001),(2,77.000999),(3,77.001001)]:
            out=self.run_match(m,self.event(12,lon,sec))
            self.assertEqual(out['segment_id'],'a')

    def test_rejects_backward_progress_teleport_and_disconnected_switch(self):
        ref=self.reference('east',[[12,77],[12,77.01]])
        m=DirectedMatcher([ref],self.config)
        self.run_match(m,self.event(12,77.001))
        self.assertEqual(self.run_match(m,self.event(12,77.0005,1))['match_status'],'unmatched')
        self.assertEqual(self.run_match(m,self.event(12,77.009,2))['match_status'],'unmatched')
        disconnected=self.reference('other',[[12.0001,77],[12.0001,77.01]])
        m=DirectedMatcher([ref,disconnected],replace(self.config,match_tolerance_m=5))
        self.run_match(m,self.event(12,77.001))
        self.assertEqual(self.run_match(m,self.event(12.0001,77.001,1))['match_status'],'unmatched')

    def test_replay_order_gap_and_explicit_reset(self):
        m=DirectedMatcher(self.chain(),self.config)
        event=self.event(12,77.0005)
        self.run_match(m,event)
        with self.assertRaisesRegex(ValueError,'duplicate_or_out_of_order'):
            self.run_match(m,event)
        self.assertIn('continuity_gap_reacquire_on_next_event',self.run_match(m,self.event(12,77.0006,61))['reasons'])
        m.reset_run(event['sim_run_id'])
        self.assertEqual(self.run_match(m,event)['match_status'],'matched')
        event['sim_run_id']='isolated-run'
        self.assertEqual(self.run_match(m,event)['match_status'],'matched')

    def test_reference_truth_and_broken_topology_rejected(self):
        refs=self.chain()
        refs[0]['payload']['true_quality']='poor'
        with self.assertRaises(ValueError): DirectedMatcher(refs,self.config)
        refs=self.chain();refs[1]['payload']['from_node']='incorrect'
        with self.assertRaises(ValueError): DirectedMatcher(refs,self.config)
        refs=self.chain();refs[0]['payload']['polyline']=[[12,77],[12,77]]
        with self.assertRaises(ValueError): DirectedMatcher(refs,self.config)

    def test_offroad_and_projection_extent_rejected(self):
        m=DirectedMatcher(self.chain(),self.config)
        self.assertEqual(self.run_match(m,self.event(12.001,77.0005))['match_status'],'unmatched')
        self.assertIn('outside_projection_area',self.run_match(m,self.event(30,77,1))['reasons'])

    def test_full_simulated_highway_has_correct_directed_progress(self):
        c=json.loads((ROOT/'sim/scenarios/highway.json').read_text())
        m=DirectedMatcher(list(public_segments(c)),self.config)
        count=0
        last={}
        for event in positions(c,42,'matching-e2e',TIME):
            out=self.run_match(m,event)
            if out['match_status']=='matched':
                count+=1
                key=(event['asset_id'],out['segment_id'])
                self.assertGreaterEqual(out['along_segment_m']+.01,last.get(key,0))
                last[key]=out['along_segment_m']
        self.assertGreater(count,1000)
        self.assertEqual(len(last),9)

class CommittedMatchingFixtureTests(unittest.TestCase):
    def test_short_skip_fixture_and_unmatched_contract(self):
        fixture=json.loads((ROOT/'fixtures/directed-short-skip.json').read_text())
        config=MatchConfig(**json.loads((ROOT/'config/matching.dev.json').read_text()))
        matcher=DirectedMatcher(fixture['references'],config)
        for event,expected in zip(fixture['positions'],fixture['expected']):
            out=matcher.match(event,TIME)['payload']
            self.assertEqual(out['match_status'],expected['status'])
            if 'segment_id' in expected: self.assertEqual(out['segment_id'],expected['segment_id'])
            if 'reason' in expected: self.assertIn(expected['reason'],out['reasons'])
            if 'skipped_segment_id' in expected: self.assertEqual(out['skipped_segments'][0]['segment_id'],expected['skipped_segment_id'])
        validate(json.loads((ROOT/'fixtures/valid/matched_position_unmatched.json').read_text()),'matched_position')

    def test_wrong_nearest_leg_does_not_snap_to_farther_hairpin_leg(self):
        case=MatchingTests();case.setUp()
        ref=case.reference('hairpin',[[12,77],[12,77.001],[12.00005,77.001],[12.00005,77]])
        matcher=DirectedMatcher([ref],case.config)
        out=matcher.match(case.event(12,77.0005,heading=270),TIME)['payload']
        self.assertEqual(out['match_status'],'unmatched')
