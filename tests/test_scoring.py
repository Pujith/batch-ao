"""Focused scoring regressions; deterministic core and acknowledged replay adapter."""
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import Mock,patch
from adapters.condense.match_worker import load_bundle
from adapters.condense.score_worker import ReplayScoring,load_parameters,run
from adapters.condense.worker import normalize
from core.scoring import PassBuilder,SegmentScorer
from core.matching import DirectedMatcher
from core.contracts import validate
from sim.publish import publish_cycle
from tests.test_streaming import Record,Producer

ROOT=Path(__file__).parents[1]
NOW='2026-11-29T00:00:00.000Z'


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs,cls.mc=load_bundle();cls.c=load_parameters()
        cls.records=[]
        publish_cycle(json.loads((ROOT/'sim/scenarios/highway.json').read_text()),None,'raw','clock',
            'score-proof',datetime(2026,11,29,tzinfo=timezone.utc),42,1e9,Event(),
            send=lambda p,t,e,k,st,**kw:cls.records.append((t,deepcopy(e))),evidence_topic='evidence')
        matcher=DirectedMatcher(cls.refs,cls.mc);builder=PassBuilder(cls.refs,cls.c)
        cls.matched=[];cls.passes=[];cls.evidence=[]
        for topic,event in cls.records:
            if topic=='raw':
                m=matcher.match(normalize(event),NOW);cls.matched.append(m)
                obs=builder.handle(m,NOW);cls.passes.extend(obs);cls.evidence.extend(obs)
            elif topic=='evidence':cls.evidence.append(event)

    def score(self,evidence):
        scorer=SegmentScorer(self.refs,self.c)
        for event in evidence:scorer.handle(event,NOW)
        return scorer

    def test_full_scenario_has_three_independent_slow_passes(self):
        slow=[e for e in self.passes if e['segment_id']=='HW_SLOW']
        self.assertEqual(len(slow),3)
        self.assertEqual(len(self.passes),9)
        for e in slow:
            validate(e,'pass_observation')
            self.assertGreater(e['payload']['journey_reference_speed_kmh'],85)
            self.assertLess(e['payload']['speed_drop_ratio'],.3)
        scorer=self.score(self.evidence);output=scorer.last[('score-proof','HW_SLOW','east')]
        validate(output,'rqi_segment');self.assertEqual(output['payload']['class'],'poor')
        self.assertEqual(output['payload']['evidence']['n_vehicles'],3)
        self.assertIsNone(output['payload']['score_terms']['vibration'])
        self.assertEqual(scorer.last[('score-proof','HW_APPROACH','east')]['payload']['class'],'unknown')

    def test_missing_or_dense_traffic_never_becomes_poor(self):
        no=[e for e in self.evidence if e['event_type']!='segment_traffic']
        self.assertEqual(self.score(no).last[('score-proof','HW_SLOW','east')]['payload']['class'],'unknown')
        dense=deepcopy(self.evidence)
        for e in dense:
            if e['event_type']=='segment_traffic':e['payload']['density_vehicles_per_km']=99
        self.assertEqual(self.score(dense).last[('score-proof','HW_SLOW','east')]['payload']['class'],'unknown')

    def test_late_traffic_reassesses_and_duplicate_pass_does_not_add_vehicle(self):
        ordered=[e for e in self.evidence if e['event_type']=='pass_observation']+[e for e in self.evidence if e['event_type']=='segment_traffic']
        scorer=self.score(ordered)
        key=('score-proof','HW_SLOW','east');self.assertEqual(scorer.last[key]['payload']['class'],'poor')
        last=deepcopy(scorer.last[key]);self.assertEqual(scorer.handle(next(e for e in ordered if e['event_type']=='pass_observation' and e['segment_id']=='HW_SLOW'),NOW),[])
        self.assertEqual(last,scorer.last[key])
        one=[e for e in ordered if e['event_type']!='pass_observation' or e['asset_id']=='TRUCK_001']
        self.assertEqual(self.score(one).last[key]['payload']['class'],'unknown')

    def test_evidence_expiry_is_unknown_not_good_and_keeps_last_value(self):
        scorer=self.score(self.evidence)
        aged={e['segment_id']:e for e in scorer.snapshot('2026-11-29T04:00:00.000Z','2026-11-29T04:00:00.000Z')}
        p=aged['HW_SLOW']['payload']
        self.assertEqual(p['class'],'unknown');self.assertEqual(p['freshness'],'stale')
        self.assertIsNone(p['rqi']);self.assertEqual(p['last_observed_class'],'poor')

    def test_pass_and_rqi_replay_suppress_committed_outputs(self):
        for role,events in [('passes',self.matched),('rqi',self.evidence)]:
            target=len(events)//2
            whole=ReplayScoring(role,self.refs,self.c);producer=Producer();consumer=Mock()
            for i,e in enumerate(events):
                key=e.get('asset_id') if role=='passes' else e.get('segment_id',e.get('sim_run_id'))
                whole.handle(Record(e,i,key=key.encode()),consumer,producer,'sink',NOW)
            replay=ReplayScoring(role,self.refs,self.c,target);resumed=Producer()
            for i,e in enumerate(events):
                key=e.get('asset_id') if role=='passes' else e.get('segment_id',e.get('sim_run_id'))
                replay.handle(Record(e,i,key=key.encode()),Mock(),resumed,'sink',NOW)
                if i==target-1:self.assertEqual(resumed.events,[])
            self.assertEqual(replay.core.seen,whole.core.seen)
            if role=='rqi':self.assertEqual(replay.core.last,whole.core.last)

    def test_all_evidence_writers_explicitly_target_partition_zero(self):
        from sim.publish import publish_record
        from tests.test_streaming import Stop
        calls=[]
        producer=Producer()
        original=producer.produce
        def tracked(*args,**kwargs):
            calls.append(kwargs.get('partition'))
            return original(*args,**kwargs)
        producer.produce=tracked
        publish_record(producer,'evidence',self.evidence[0],'HW_APPROACH',Stop(),partition=0)
        self.assertEqual(calls,[0])
        calls=[]
        runtime=ReplayScoring('passes',self.refs,self.c)
        for i,e in enumerate(self.matched):
            runtime.handle(Record(e,i),Mock(),producer,'evidence',NOW)
        self.assertTrue(calls);self.assertEqual(set(calls),{0})
        routes=[]
        publish_cycle(json.loads((ROOT/'sim/scenarios/highway.json').read_text()),None,'raw','clock',
            'routing-proof',datetime(2026,11,29,tzinfo=timezone.utc),42,1e9,Event(),
            send=lambda p,t,e,k,st,**kw:routes.append((t,kw.get('partition'))),evidence_topic='evidence')
        self.assertTrue(any(t=='evidence' for t,p in routes))
        self.assertTrue(all(p==0 for t,p in routes if t=='evidence'))
        self.assertTrue(all(p is None for t,p in routes if t!='evidence'))

    def test_rqi_refuses_evidence_from_other_partitions_without_commit(self):
        event=next(e for e in self.evidence if e['event_type']=='segment_traffic')
        runtime=ReplayScoring('rqi',self.refs,self.c,partition=1,count=2)
        consumer=Mock();producer=Producer()
        with self.assertRaisesRegex(RuntimeError,'outside_partition_zero'):
            runtime.handle(Record(event,0,key=event['segment_id'].encode(),partition=1),consumer,producer,'rqi',NOW)
        self.assertEqual(producer.events,[]);consumer.commit.assert_not_called()

    def test_two_partition_topic_starts_and_checks_unused_evidence_lane(self):
        from confluent_kafka import TopicPartition,OFFSET_INVALID
        topics=('team.evidence','team.rqi')
        env={'ROAD_QI_STAGE':'rqi','ROAD_QI_SCORING_PROFILE':'proposed-dev',
             'KAFKA_INPUT_TOPIC':topics[0],'KAFKA_OUTPUT_TOPIC':topics[1],
             'KAFKA_CONSUMER_GROUP':'team.rqi-v1','KAFKA_TOPIC_PREFIX':'team.',
             'KAFKA_BOOTSTRAP_SERVERS':'localhost:9092','KAFKA_SECURITY_PROTOCOL':'PLAINTEXT'}
        metadata=Mock(topics={t:Mock(error=None,partitions={0:Mock(),1:Mock()}) for t in topics})
        consumer=Mock();consumer.list_topics.return_value=metadata
        consumer.get_watermark_offsets.return_value=(0,0)
        consumer.committed.return_value=[TopicPartition(topics[0],0,OFFSET_INVALID),TopicPartition(topics[0],1,OFFSET_INVALID)]
        def subscribe(*args,**kwargs):kwargs['on_assign'](consumer,[TopicPartition(topics[0],0),TopicPartition(topics[0],1)])
        consumer.subscribe.side_effect=subscribe
        consumer.poll.side_effect=RuntimeError('test_end')
        with patch('confluent_kafka.admin.AdminClient') as admin,patch('confluent_kafka.Consumer',return_value=consumer),patch('confluent_kafka.Producer'),patch('adapters.condense.score_worker.signal.signal'):
            admin.return_value.list_topics.return_value=metadata
            with self.assertRaisesRegex(RuntimeError,'test_end'):run(env)
            self.assertEqual({(p.partition,p.offset) for p in consumer.assign.call_args.args[0]},{(0,0),(1,0)})
            consumer.get_watermark_offsets.return_value=(0,1)
            with self.assertRaisesRegex(RuntimeError,'outside_partition_zero'):run(env)

    def test_stops_do_not_enter_moving_median(self):
        from datetime import timedelta
        from core.events import utc_text
        builder=PassBuilder(self.refs,self.c)
        first=deepcopy(self.matched[0]);base=datetime(2026,11,29,tzinfo=timezone.utc)
        outputs=[]
        for i in range(20):
            e=deepcopy(first);e['event_id']='stop-'+str(i)
            e['event_time']=e['timestamp']=utc_text(base+timedelta(seconds=i))
            e['source_position']['speed_kmh']=0 if 5<=i<=12 else 90
            e['payload']['along_segment_m']=min(i,5)*25+max(0,i-12)*25
            if i==19:
                e['payload']['segment_id']='HW_SLOW';e['payload']['along_segment_m']=0
            outputs.extend(builder.handle(e,NOW))
        obs=outputs[0]['payload']
        self.assertEqual(obs['moving_median_speed_kmh'],90)
        self.assertTrue(obs['stop_detected']);self.assertGreater(obs['stopped_time_s'],0)
        self.assertLess(obs['n_moving_samples'],19)

    def test_delivery_failure_never_commits(self):
        runtime=ReplayScoring('rqi',self.refs,self.c);consumer=Mock();event=next(e for e in self.evidence if e['event_type']=='segment_traffic')
        with self.assertRaisesRegex(RuntimeError,'output_unconfirmed'):
            runtime.handle(Record(event,0,key=event['segment_id'].encode()),consumer,Producer(fail=True),'sink',NOW)
        consumer.commit.assert_not_called()
        self.assertTrue(runtime.failed)


if __name__=='__main__':unittest.main()
