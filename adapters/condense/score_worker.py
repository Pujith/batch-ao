"""Bounded replay adapters for pass and RQI roles; no offset resets/auto topics.

Passes support asset-keyed matched partitions. Cross-vehicle scoring consumes one
ordered evidence partition 0 (passes, explicit traffic, simulation clock).
The evidence topic may have multiple partitions; every writer pins evidence to 0.
Other evidence partitions must remain unused; unexpected records fail closed.
All outputs for an input are acknowledged before its synchronous offset commit.
"""
from datetime import datetime, timezone
from importlib.resources import files
import hashlib
import json
import logging
import os
import signal
import time
import zlib
from adapters.condense.worker import settings
from adapters.condense.match_worker import load_bundle, topic_layout, ReplayMatcher
from adapters.condense.kafka_config import commit_confirmed, error_label
from core.scoring import PassBuilder, SegmentScorer, ident, check_config
from core.events import utc_text

LOG=logging.getLogger(__name__)


def load_parameters():
    return check_config(json.loads(files('config').joinpath('scoring.dev.json').read_text()))


class ReplayScoring:
    def __init__(self,stage,references,parameters,target=0,partition=0,count=1):
        self.stage=stage;self.parameters=parameters;self.target=target;self.partition=partition;self.count=count
        self.core=PassBuilder(references,parameters) if stage=='passes' else SegmentScorer(references,parameters)
        self.next_offset=0;self.failed=False;self.counts=dict(replayed=0,received=0,published=0)

    def handle(self,message,consumer,producer,topic,now):
        if self.failed: raise RuntimeError('scoring_reconstruction_required')
        try:
            if self.stage=='rqi' and message.partition()!=0:
                raise RuntimeError('scoring_evidence_outside_partition_zero')
            if message.partition()!=self.partition or message.offset()!=self.next_offset:
                raise RuntimeError('scoring_history_gap')
            if self.next_offset>=self.parameters['max_records']:raise RuntimeError('scoring_record_budget_exhausted')
            event=json.loads(message.value());key=event.get('asset_id') if self.stage=='passes' else event.get('segment_id',event.get('sim_run_id'))
            if not isinstance(key,str) or message.key()!=key.encode():raise ValueError('scoring_key_mismatch')
            if self.stage=='passes' and zlib.crc32(key.encode())%self.count!=self.partition:
                raise ValueError('scoring_asset_partition_mismatch')
            replay=self.next_offset<self.target
            outputs=self.core.handle(event,now)
            self.counts['replayed' if replay else 'received']+=1
            if not replay:
                for output in outputs:
                    result=[]
                    producer.produce(topic,key=output['segment_id'].encode(),value=json.dumps(output,allow_nan=False).encode(),
                        on_delivery=lambda error,message,result=result:result.append(error),
                        **({'partition':0} if self.stage=='passes' else {}))
                    if producer.flush(15) or not result or result[0] is not None:raise RuntimeError('scoring_output_unconfirmed')
                    self.counts['published']+=1
                    LOG.info('%s_output_confirmed segment=%s class=%s',self.stage,output['segment_id'],output['payload'].get('class','pass'))
                commit_confirmed(consumer,message)
            self.next_offset+=1
            if replay and self.next_offset==self.target:
                LOG.info('scoring_replay_complete partition=%s records=%s',self.partition,self.target)
        except Exception:
            self.failed=True;raise


def run(env):
    from confluent_kafka import Consumer,Producer,TopicPartition,OFFSET_INVALID
    from confluent_kafka.admin import AdminClient
    stage=env['ROAD_QI_STAGE'];config=settings(env);refs,_=load_bundle();params=load_parameters()
    if env.get('ROAD_QI_SCORING_PROFILE')!='proposed-dev':
        raise ValueError('scoring_requires_ROAD_QI_SCORING_PROFILE_proposed-dev')
    source,sink=env['KAFKA_INPUT_TOPIC'],env['KAFKA_OUTPUT_TOPIC']
    layout=topic_layout(AdminClient(config),source,sink)
    material=dict(stage=stage,source=source,sink=sink,refs=refs,params=params,layout=layout,algorithm='pass-rqi-demo-v1',evidence_partition=0,routing_version='pinned-evidence-v1')
    group=env['KAFKA_CONSUMER_GROUP']+'-'+ident(material)[:12]
    consumer=Consumer({**config,'group.id':group,'enable.auto.commit':False,'enable.auto.offset.store':False,
        'auto.offset.reset':'error','allow.auto.create.topics':False,'max.poll.interval.ms':120000})
    producer=Producer({**config,'enable.idempotence':True,'partitioner':'consistent','delivery.timeout.ms':10000})
    runtimes={};stopped=False
    def stop(*args):
        nonlocal stopped
        stopped=True
    def layout_check(client):
        if topic_layout(client,source,sink)!=layout:raise RuntimeError('scoring_partition_layout_changed')
        if stage=='rqi':
            # Check ALL evidence lanes even if this consumer owns only lane 0.
            # Nonzero end offsets also reject expired misrouted history.
            for partition in range(1,layout[0]):
                low,high=client.get_watermark_offsets(TopicPartition(source,partition),timeout=10,cached=False)
                if low!=0 or high!=0:
                    raise RuntimeError('scoring_evidence_outside_partition_zero')
    def assigned(client,parts):
        layout_check(client)
        committed=client.committed(parts,timeout=10);targets={(p.topic,p.partition):p for p in committed}
        rebuilt={}
        for part in parts:
            if part.topic!=source or not 0<=part.partition<layout[0]: raise RuntimeError('scoring_invalid_assignment')
            target=targets.get((source,part.partition))
            if target is None or target.error is not None:raise RuntimeError('scoring_commit_unavailable')
            target=0 if target.offset==OFFSET_INVALID else target.offset
            low,high=client.get_watermark_offsets(part,timeout=10,cached=False)
            if stage=='rqi' and part.partition!=0 and target!=0:
                raise RuntimeError('scoring_evidence_outside_partition_zero')
            ReplayMatcher.check_history(low,high,target)
            rebuilt[part.partition]=ReplayScoring(stage,refs,params,target,part.partition,layout[0])
        runtimes.clear();runtimes.update(rebuilt)
        client.assign([TopicPartition(source,p.partition,0) for p in parts])
        for partition,runtime in sorted(runtimes.items()):
            LOG.info('scoring_assigned role=%s partition=%s replay_until_offset=%s effective_group=%s',stage,partition,runtime.target,group)
    def revoked(*args):runtimes.clear()
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,stop)
    try:
        consumer.subscribe([source],on_assign=assigned,on_revoke=revoked,on_lost=revoked)
        LOG.info('scoring_started role=%s input_partitions=%s output_partitions=%s',stage,*layout)
        heartbeat=time.monotonic()
        while not stopped:
            message=consumer.poll(1)
            if time.monotonic()-heartbeat>=30:
                layout_check(consumer)
                for partition,runtime in sorted(runtimes.items()):
                    low,high=consumer.get_watermark_offsets(TopicPartition(source,partition),timeout=10,cached=False)
                    ReplayMatcher.check_history(low,high,max(runtime.target,runtime.next_offset))
                    LOG.info('scoring_heartbeat role=%s partition=%s next_offset=%s counts=%s',stage,partition,runtime.next_offset,runtime.counts)
                heartbeat=time.monotonic()
            if message is None:continue
            if message.error():
                LOG.error('scoring_poll_error code=%s',error_label(message.error()));raise RuntimeError('scoring_poll_failed')
            runtime=runtimes.get(message.partition())
            if runtime is None or message.topic()!=source:raise RuntimeError('scoring_unassigned_record')
            runtime.handle(message,consumer,producer,sink,utc_text(datetime.now(timezone.utc)))
    finally:
        producer.flush(15);consumer.close()


def main():
    import sys
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s',stream=sys.stdout)
    try:run(os.environ)
    except Exception as error:
        # No raw exceptions, payloads, broker strings or credential values.
        LOG.error('scoring_failed type=%s',type(error).__name__)
        if str(error).startswith(('scoring_','matching_history_')):LOG.error('%s',error)
        raise SystemExit(1)


if __name__=='__main__':main()
