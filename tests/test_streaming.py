"""Transport-level proof with deterministic broker doubles, not a live Kafka test."""
import copy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, patch

from adapters.condense.kafka_config import connection_settings, ensure_topics, error_label
from adapters.condense.match_worker import ReplayMatcher, load_bundle, matching_group
from adapters.condense.worker import normalize
from core.contracts import ClockGuard, validate
from sim.generate import positions
from sim.publish import PublishStopped, publish_cycle, publish_record

ROOT = Path(__file__).parents[1]
TIME = '2026-11-29T00:00:00.000Z'


class Record:
    def __init__(self, event, offset, key=None, partition=0, topic="assigned.normalized"):
        self.event = copy.deepcopy(event)
        self.index = offset
        self.partition_id = partition
        self.topic_name = topic
        self.record_key = event['asset_id'].encode() if key is None else key

    def value(self): return json.dumps(self.event).encode()
    def key(self): return self.record_key
    def offset(self): return self.index
    def partition(self): return self.partition_id
    def topic(self): return self.topic_name


class Producer:
    def __init__(self, fail=False):
        self.events = []
        self.fail = fail

    def produce(self, topic, key, value, on_delivery, **kwargs):
        self.events.append((topic, key, json.loads(value)))
        if not self.fail: on_delivery(None, None)

    def flush(self, timeout): return 1 if self.fail else 0
    def poll(self, timeout): pass


class Stop:
    def __init__(self): self.waits=[]
    def wait(self, seconds): self.waits.append(seconds); return False
    def is_set(self): return False


class StreamingTests(unittest.TestCase):
    def setUp(self):
        self.references, self.config = load_bundle()
        self.scenario = json.loads((ROOT/'sim/scenarios/highway.json').read_text())
        self.raw = list(positions(self.scenario,42,'stream-proof',TIME))
        self.events = [normalize(x) for x in self.raw]

    def runtime(self, target=0, **kwargs):
        return ReplayMatcher(self.references,self.config,target,**kwargs)

    def test_full_transport_pipeline_and_committed_reconstruction(self):
        producer, consumer = Producer(), Mock()
        whole=self.runtime()
        for offset,event in enumerate(self.events):
            whole.handle(Record(event,offset),consumer,producer,'team.matched',TIME)
        expected=[x[2] for x in producer.events]
        self.assertEqual(len(expected),1108)
        self.assertEqual(sum(e['payload']['match_status']=='matched' for e in expected),1100)
        # Restart at 500: no outputs/commits while reconstructing those 500 records.
        recovered=self.runtime(500); resumed=Producer(); consumer=Mock()
        for offset,event in enumerate(self.events[:500]):
            recovered.handle(Record(event,offset),consumer,resumed,'team.matched',TIME)
        self.assertEqual(resumed.events,[])
        consumer.commit.assert_not_called()
        for offset,event in enumerate(self.events[500:],500):
            recovered.handle(Record(event,offset),consumer,resumed,'team.matched',TIME)
        self.assertEqual([x[2] for x in resumed.events],expected[500:])
        self.assertEqual(consumer.commit.call_count,len(self.events)-500)

    def test_delivery_failure_restarts_without_committing_or_reusing_dirty_state(self):
        m=self.runtime(); consumer=Mock(); failed=Producer(fail=True)
        with self.assertRaises(RuntimeError):
            m.handle(Record(self.events[0],0),consumer,failed,'team.matched',TIME)
        consumer.commit.assert_not_called()
        with self.assertRaisesRegex(RuntimeError,'requires_reconstruction'):
            m.handle(Record(self.events[0],0),consumer,Producer(),'team.matched',TIME)
        output=Producer()
        self.runtime().handle(Record(self.events[0],0),consumer,output,'team.matched',TIME)
        self.assertEqual(output.events[0][2]['event_id'],failed.events[0][2]['event_id'])

    def test_crash_after_output_before_commit_repeats_same_id(self):
        m=self.runtime(); consumer=Mock(); producer=Producer()
        m.handle(Record(self.events[0],0),consumer,producer,'team.matched',TIME)
        consumer.commit.side_effect=RuntimeError('test crash')
        with self.assertRaises(RuntimeError):
            m.handle(Record(self.events[1],1),consumer,producer,'team.matched',TIME)
        recovered=self.runtime(1); consumer=Mock(); resumed=Producer()
        recovered.handle(Record(self.events[0],0),consumer,resumed,'team.matched',TIME)
        recovered.handle(Record(self.events[1],1),consumer,resumed,'team.matched',TIME)
        self.assertEqual(resumed.events[0][2],producer.events[1][2])

    def test_duplicate_normalizations_do_not_advance_matching_state(self):
        m=self.runtime(); consumer=Mock(); producer=Producer()
        first=self.events[0]
        m.handle(Record(first,0),consumer,producer,'team.matched',TIME)
        duplicate=copy.deepcopy(first)
        duplicate['processed_at']=duplicate['ingested_at']=TIME
        m.handle(Record(duplicate,1),consumer,producer,'team.matched',TIME)
        self.assertEqual(len(producer.events),1)
        self.assertEqual(m.counts['dropped'],1)
        self.assertEqual(consumer.commit.call_count,2)

    def test_changed_content_same_identity_is_fatal(self):
        m=self.runtime(); c=Mock(); p=Producer()
        m.handle(Record(self.events[0],0),c,p,'team.matched',TIME)
        mutated=copy.deepcopy(self.events[0]);mutated['payload']['heading_deg']=91
        with self.assertRaisesRegex(RuntimeError,'source_identity_reused'):
            m.handle(Record(mutated,1),c,p,'team.matched',TIME)
        self.assertEqual(c.commit.call_count,1)

    def test_late_invalid_and_wrong_key_diagnostics_are_not_false_matches(self):
        m=self.runtime(); c=Mock(); p=Producer()
        first=self.events[0];m.handle(Record(first,0),c,p,'team.matched',TIME)
        late=copy.deepcopy(first);late['event_id']='late'
        m.handle(Record(late,1),c,p,'team.matched',TIME)
        m.handle(Record(first,2,key=b'wrong'),c,p,'team.matched',TIME)
        bad=copy.deepcopy(first);bad['payload']['true_quality']='poor'
        m.handle(Record(bad,3),c,p,'team.matched',TIME)
        self.assertEqual(len(p.events),1)
        self.assertEqual(m.counts['dropped'],3)
        self.assertEqual(c.commit.call_count,4)

    def test_history_truncation_holes_and_budget_fail_closed(self):
        for values in [(1,100,50),(0,10,50)]:
            with self.assertRaises(RuntimeError): ReplayMatcher.check_history(*values)
        ReplayMatcher.check_history(0,10,5)
        with self.assertRaisesRegex(RuntimeError,'history_gap'):
            self.runtime().handle(Record(self.events[0],1),Mock(),Producer(),'team.matched',TIME)
        m=self.runtime(max_records=1)
        m.handle(Record(self.events[0],0),Mock(),Producer(),'team.matched',TIME)
        with self.assertRaisesRegex(RuntimeError,'budget_exhausted'):
            m.handle(Record(self.events[1],1),Mock(),Producer(),'team.matched',TIME)

    def test_group_names_bind_parameters_geometry_topics(self):
        a=matching_group('assigned.match','in','out',self.references,self.config)
        self.assertTrue(a.startswith('assigned.match-'))
        self.assertEqual(a,matching_group('assigned.match','in','out',self.references,self.config))
        b=matching_group('assigned.match','in','out',self.references,replace(self.config,k_switch=3))
        self.assertNotEqual(a,b)
        self.assertNotEqual(a,matching_group('assigned.match','in','different',self.references,self.config))

    def test_topic_preflight_does_not_request_or_create_a_missing_topic(self):
        client=Mock();client.list_topics.return_value.topics={}
        with self.assertRaisesRegex(RuntimeError,'topic_unavailable'): ensure_topics(client,['assigned.raw'])
        client.list_topics.assert_called_once_with(timeout=10)
        topic=Mock(error=None,partitions={0:Mock(),1:Mock()})
        client.list_topics.return_value.topics={'assigned.raw':topic}
        self.assertEqual(ensure_topics(client,['assigned.raw']).topics['assigned.raw'],topic)

    def test_safe_error_names_and_sasl_spelling(self):
        error=Mock();error.name.return_value='UNKNOWN_TOPIC_OR_PART'
        self.assertEqual(error_label(error),'UNKNOWN_TOPIC_OR_PART')
        error.name.return_value='password=secret'
        self.assertEqual(error_label(error),'UNKNOWN')
        env={'KAFKA_BOOTSTRAP_SERVERS':'broker:9093','KAFKA_SECURITY_PROTOCOL':'SASL_PLAINTEXT',
             'KAFKA_SASL_MECHANISM':'SCRAM_SHA_512','KAFKA_SASL_USERNAME':'test','KAFKA_SASL_PASSWORD':'test-only'}
        with self.assertRaises(ValueError): connection_settings(env)
        env['KAFKA_SASL_MECHANISM']='SCRAM-SHA-512'
        self.assertEqual(connection_settings(env)['sasl.mechanism'],'SCRAM-SHA-512')

    def test_publisher_pacing_controls_truth_separation_and_physics(self):
        captured=[]; stop=Stop()
        # Small scenario proves pacing without wall-clock sleeps.
        config=copy.deepcopy(self.scenario);config['vehicle_count']=1
        for segment in config['segments']: segment['length_m']=10
        def send(producer,topic,event,key,flag,**kw): captured.append((topic,key,copy.deepcopy(event)))
        count,end=publish_cycle(config,None,'raw','control','paced-run',datetime(2026,11,29,tzinfo=timezone.utc),42,10,
                                stop,monotonic=lambda:100,now=lambda:TIME,send=send)
        pos=[e for topic,key,e in captured if topic=='raw']
        self.assertEqual(count,len(pos));self.assertEqual(len(stop.waits),len(pos))
        origin=datetime.fromisoformat(pos[0]['event_time'])
        for e,wait in zip(pos,stop.waits):
            validate(e,'position')
            self.assertAlmostEqual(wait,(datetime.fromisoformat(e['event_time'])-origin).total_seconds()/10)
            self.assertNotIn('true_quality',e['payload'])
            self.assertNotIn('segment_id',e['payload'])
        controls=[e for topic,key,e in captured if topic=='control']
        guard=ClockGuard()
        for event in controls: guard.accept(event)
        self.assertEqual(controls[0]['payload']['lifecycle'],'started')
        self.assertEqual(controls[-1]['payload']['lifecycle'],'ended')
        self.assertEqual(controls[-1]['event_time'],pos[-1]['event_time'])
        self.assertEqual(controls[-1]['payload']['mode'],'accelerated')

    def test_publisher_retries_identical_bytes_and_stops(self):
        producer=Mock(); delivered=[]; attempt=0
        def produce(topic,key,value,on_delivery):
            nonlocal attempt
            attempt+=1;delivered.append((key,value));on_delivery('temporary' if attempt==1 else None,None)
        producer.produce.side_effect=produce
        event=self.raw[0]
        publish_record(producer,'raw',event,event['asset_id'],threading.Event(),wait=lambda delay:False)
        self.assertEqual(len(delivered),2)
        self.assertEqual(delivered[0],delivered[1])
        stopped=threading.Event();stopped.set()
        with self.assertRaises(PublishStopped): publish_record(producer,'raw',event,'key',stopped)
        producer.produce.side_effect=lambda *a,**kw:kw['on_delivery']('failed',None)
        with self.assertRaisesRegex(RuntimeError,'delivery_unconfirmed'):
            publish_record(producer,'raw',event,'key',threading.Event(),attempts=1)

    def test_signal_pause_is_not_misreported_as_end(self):
        stop=threading.Event();captured=[]
        def send(producer,topic,event,key,flag,**kw):
            captured.append(event)
            if topic=='raw': stop.set();raise PublishStopped()
        with self.assertRaises(PublishStopped):
            publish_cycle(self.scenario,None,'raw','control','paused-run',datetime(2026,11,29,tzinfo=timezone.utc),42,1,
                          stop,now=lambda:TIME,send=send)
        lifecycles=[e['payload']['lifecycle'] for e in captured if e['event_type']=='sim_control']
        self.assertEqual(lifecycles,['started','paused'])

class OffsetCommitTests(unittest.TestCase):
    def test_partition_commit_error_fails_instead_of_logging_success(self):
        from adapters.condense.kafka_config import commit_confirmed
        consumer=Mock(); consumer.commit.return_value=[Mock(error=object())]
        with self.assertRaisesRegex(RuntimeError,'commit_unconfirmed'):
            commit_confirmed(consumer,Mock())

class KafkaCallbackTests(unittest.TestCase):
    def test_assignment_replays_committed_prefix_then_publishes_new_record(self):
        import signal
        import confluent_kafka
        from adapters.condense.match_worker import run_kafka
        scenario=json.loads((ROOT/'sim/scenarios/highway.json').read_text())
        events=[normalize(x) for x in list(positions(scenario,42,'callback-test',TIME))[:2]]
        records=[Record(e,i) for i,e in enumerate(events)]
        for record in records: record.error=lambda:None
        consumer=Mock();producer=Producer();handlers={}
        topic='assigned.normalized';out='assigned.matched'
        consumer.list_topics.return_value.topics={name:Mock(error=None,partitions={0:Mock()}) for name in (topic,out)}
        consumer.committed.return_value=[confluent_kafka.TopicPartition(topic,0,1)]
        consumer.get_watermark_offsets.return_value=(0,2)
        consumer.subscribe.side_effect=lambda topics,**kw:kw['on_assign'](consumer,[confluent_kafka.TopicPartition(topic,0)])
        def poll(timeout):
            if records: return records.pop(0)
            handlers[signal.SIGTERM](None,None)
            return None
        consumer.poll.side_effect=poll
        env={'KAFKA_BOOTSTRAP_SERVERS':'unused:9092','KAFKA_SECURITY_PROTOCOL':'PLAINTEXT',
             'KAFKA_TOPIC_PREFIX':'assigned.','KAFKA_INPUT_TOPIC':topic,'KAFKA_OUTPUT_TOPIC':out,
             'KAFKA_CONSUMER_GROUP':'assigned.matcher'}
        with patch('confluent_kafka.Consumer',return_value=consumer) as factory, patch('confluent_kafka.admin.AdminClient',return_value=consumer), patch('confluent_kafka.Producer',return_value=producer), patch('signal.signal',side_effect=lambda sig,fn:handlers.update({sig:fn})):
            run_kafka(env)
        self.assertEqual(len(producer.events),1)
        self.assertEqual(producer.events[0][2]['source_event_ids'],[events[1]['event_id']])
        self.assertEqual(consumer.commit.call_count,1)
        self.assertEqual(consumer.assign.call_args.args[0][0].offset,0)
        self.assertTrue(factory.call_args.args[0]['group.id'].startswith('assigned.matcher-'))
        consumer.close.assert_called_once()

class PartitionedMatchingTests(unittest.TestCase):
    def setUp(self):
        import zlib
        self.references,self.config=load_bundle()
        scenario=json.loads((ROOT/'sim/scenarios/highway.json').read_text())
        scenario['vehicle_count']=4  # TRUCK_004 maps to partition 1 under CRC32.
        events=[normalize(e) for e in positions(scenario,42,'two-partition-proof',TIME)]
        offsets=[0,0]; self.records=[]
        for event in events:
            part=zlib.crc32(event['asset_id'].encode())%2
            self.records.append(Record(event,offsets[part],partition=part))
            offsets[part]+=1
        self.assertTrue(all(offsets))

    def test_two_partition_stream_and_independent_replay_offsets_match_baseline(self):
        baseline=ReplayMatcher(self.references,self.config);expected={}
        for index,record in enumerate(self.records):
            out=baseline.handle(Record(record.event,index),Mock(),Producer(),'out',TIME)
            expected[out['event_id']]=out
        targets={0:123,1:99}
        workers={p:ReplayMatcher(self.references,self.config,targets[p],partition=p,partition_count=2) for p in (0,1)}
        producers={p:Producer() for p in (0,1)}; consumers={p:Mock() for p in (0,1)}
        expected_new=[]
        # Process all of partition 1 first: cross-partition event time can regress.
        for record in sorted(self.records,key=lambda r:-r.partition()):
            p=record.partition()
            workers[p].handle(record,consumers[p],producers[p],'out',TIME)
            if record.offset()>=targets[p]: expected_new.append(record.event['event_id'])
        actual=[e for producer in producers.values() for _,_,e in producer.events]
        self.assertEqual(sorted(e['source_event_ids'][0] for e in actual),sorted(expected_new))
        for e in actual: self.assertEqual(e,expected[e['event_id']])
        for p in (0,1):
            self.assertEqual(workers[p].counts['replayed'],targets[p])
            self.assertEqual(consumers[p].commit.call_count,len(producers[p].events))

    def test_mispartitioned_asset_is_fatal_without_commit(self):
        event=self.records[0].event
        consumer=Mock()
        worker=ReplayMatcher(self.references,self.config,partition=1,partition_count=2)
        with self.assertRaisesRegex(RuntimeError,'asset_partition_mismatch'):
            worker.handle(Record(event,0,partition=1),consumer,Producer(),'out',TIME)
        consumer.commit.assert_not_called()

    def test_layout_fingerprint_changes_and_plaintext_ignores_ca_path(self):
        a=matching_group('team.match','in','out',self.references,self.config,(1,1))
        b=matching_group('team.match','in','out',self.references,self.config,(2,2))
        self.assertNotEqual(a,b)
        env={'KAFKA_BOOTSTRAP_SERVERS':'unused:9092','KAFKA_SECURITY_PROTOCOL':'SASL_PLAINTEXT',
             'KAFKA_SASL_MECHANISM':'SCRAM-SHA-512','KAFKA_SASL_USERNAME':'fixture',
             'KAFKA_SASL_PASSWORD':'fixture-only','KAFKA_SSL_CA_LOCATION':'SASL_PLAINTEXT'}
        self.assertNotIn('ssl.ca.location',connection_settings(env))
        env['KAFKA_SECURITY_PROTOCOL']='SASL_SSL';env['KAFKA_SSL_CA_LOCATION']='/mounted/ca.pem'
        self.assertEqual(connection_settings(env)['ssl.ca.location'],'/mounted/ca.pem')

    def test_kafka_assignment_with_two_partitions_and_distinct_commits(self):
        import signal
        import confluent_kafka
        from adapters.condense.match_worker import run_kafka
        first=[r for r in self.records if r.partition()==0][:2]
        other=[r for r in self.records if r.partition()==1][:1]
        records=[first[0],other[0],first[1]]
        for r in records:r.error=lambda:None
        consumer=Mock();producer=Producer();handlers={}
        topic='assigned.normalized';output='assigned.matched'
        consumer.list_topics.return_value.topics={n:Mock(error=None,partitions={0:Mock(),1:Mock()}) for n in (topic,output)}
        consumer.committed.return_value=[confluent_kafka.TopicPartition(topic,0,1),confluent_kafka.TopicPartition(topic,1,0)]
        consumer.get_watermark_offsets.return_value=(0,2)
        consumer.subscribe.side_effect=lambda topics,**kw:kw['on_assign'](consumer,[confluent_kafka.TopicPartition(topic,p) for p in (0,1)])
        def poll(timeout):
            if records:return records.pop(0)
            handlers[signal.SIGTERM](None,None);return None
        consumer.poll.side_effect=poll
        env={'KAFKA_BOOTSTRAP_SERVERS':'unused:9092','KAFKA_SECURITY_PROTOCOL':'PLAINTEXT',
             'KAFKA_TOPIC_PREFIX':'assigned.','KAFKA_INPUT_TOPIC':topic,'KAFKA_OUTPUT_TOPIC':output,
             'KAFKA_CONSUMER_GROUP':'assigned.matcher'}
        with patch('confluent_kafka.Consumer',return_value=consumer),patch('confluent_kafka.admin.AdminClient',return_value=consumer),patch('confluent_kafka.Producer',return_value=producer),patch('signal.signal',side_effect=lambda sig,fn:handlers.update({sig:fn})):
            run_kafka(env)
        self.assertEqual(len(producer.events),2)
        self.assertEqual(consumer.commit.call_count,2)
        self.assertEqual({(tp.partition,tp.offset) for tp in consumer.assign.call_args.args[0]},{(0,0),(1,0)})

class PartitionLayoutChangeTests(unittest.TestCase):
    def test_changed_partition_layout_fails_before_assignment_or_output(self):
        import confluent_kafka
        from adapters.condense.match_worker import run_kafka
        topic,output='assigned.normalized','assigned.matched'
        initial=Mock(topics={n:Mock(error=None,partitions={0:Mock()}) for n in (topic,output)})
        changed=Mock(topics={n:Mock(error=None,partitions={0:Mock(),1:Mock()}) for n in (topic,output)})
        metadata=Mock();metadata.list_topics.return_value=initial
        consumer=Mock();consumer.list_topics.return_value=changed
        consumer.subscribe.side_effect=lambda topics,**kw:kw['on_assign'](consumer,[confluent_kafka.TopicPartition(topic,0)])
        env={'KAFKA_BOOTSTRAP_SERVERS':'unused:9092','KAFKA_SECURITY_PROTOCOL':'PLAINTEXT',
             'KAFKA_TOPIC_PREFIX':'assigned.','KAFKA_INPUT_TOPIC':topic,'KAFKA_OUTPUT_TOPIC':output,
             'KAFKA_CONSUMER_GROUP':'assigned.matcher'}
        producer=Producer()
        with patch('confluent_kafka.Consumer',return_value=consumer),patch('confluent_kafka.admin.AdminClient',return_value=metadata),patch('confluent_kafka.Producer',return_value=producer),patch('signal.signal'):
            with self.assertRaisesRegex(RuntimeError,'partition_layout_changed'):run_kafka(env)
        consumer.assign.assert_not_called()
        consumer.commit.assert_not_called()
        self.assertEqual(producer.events,[])
        consumer.close.assert_called_once()
