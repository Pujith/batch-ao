"""Kafka matching with fail-closed, retained-input reconstruction on assignment.

Fixed-partition-layout ordered prototype. Replays committed input without republishing;
output/offset crashes can duplicate output with stable IDs (at-least-once).
"""
from datetime import datetime, timezone
from importlib.resources import files
import hashlib
import json
import logging
import os
import signal
import sys
import time
import zlib

from adapters.condense.worker import publish_confirmed, settings
from adapters.condense.kafka_config import ensure_topics, error_label, commit_confirmed, ConfigurationError
from core.contracts import validate
from core.events import utc_text
from core.matching import DirectedMatcher, MatchConfig

LOG = logging.getLogger(__name__)


def load_bundle():
    references = json.loads(files('config').joinpath('reference-segments.rerouting.dev.json').read_text())
    config = MatchConfig(**json.loads(files('config').joinpath('matching.dev.json').read_text()))
    return references, config


def matching_group(base, input_topic, output_topic, references, config, partition_layout=(1, 1)):
    from dataclasses import asdict
    material = dict(input=input_topic, output=output_topic, references=references,
                    config=asdict(config), algorithm='partitioned-replay-match-v2',
                    partition_layout=partition_layout, partitioner='consistent-crc32')
    fingerprint = hashlib.sha256(json.dumps(material, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:12]
    return base + '-' + fingerprint


class ReplayMatcher:
    """Replay one uncompacted partition from offset zero to committed-next offset.

    No checkpoints on ephemeral disk. If Kafka history is truncated, stop rather
    than treating missing observations as a fresh match. State for this partition is bounded
    by max_records; exceeding the bound requires an explicit new demo topic/run
    deployment plan, never silent eviction.
    """
    def __init__(self, references, config, committed_next=0, max_records=100000, partition=0, partition_count=1):
        if type(committed_next) is not int or committed_next < 0:
            raise ValueError('invalid committed offset')
        if type(partition_count) is not int or partition_count < 1 or type(partition) is not int or not 0 <= partition < partition_count:
            raise ValueError('invalid partition layout')
        self.partition = partition
        self.partition_count = partition_count
        self.matcher = DirectedMatcher(references, config)
        self.committed_next = committed_next
        self.next_offset = 0
        self.max_records = max_records
        self.seen = {}
        self.counts = dict(replayed=0, received=0, published=0, dropped=0)
        self.failed = False

    @staticmethod
    def check_history(low, high, committed_next):
        if low != 0 or high < committed_next:
            raise RuntimeError('matching_history_missing; do_not_reset_offsets_to_bypass')

    def handle(self, message, consumer, producer, output_topic, processed_at):
        if self.failed:
            raise RuntimeError('matcher_requires_reconstruction_after_failure')
        try:
            return self._handle(message, consumer, producer, output_topic, processed_at)
        except Exception:
            self.failed = True
            raise

    def _handle(self, message, consumer, producer, output_topic, processed_at):
        if message.partition() != self.partition or message.offset() != self.next_offset:
            raise RuntimeError('matching_input_history_gap_or_reordered_offset')
        if self.next_offset >= self.max_records:
            raise RuntimeError('matching_record_budget_exhausted')
        replay = message.offset() < self.committed_next
        self.counts['replayed' if replay else 'received'] += 1
        event, reason = None, None
        try:
            event = json.loads(message.value())
            validate(event, 'normalized_position')
            if message.key() != event['asset_id'].encode():
                raise ValueError('asset_key_mismatch')
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            reason = 'invalid_normalized_position_or_key'
            event = None
        result = None
        if event is not None:
            if zlib.crc32(event['asset_id'].encode()) % self.partition_count != self.partition:
                raise RuntimeError('matching_asset_partition_mismatch; require_consistent_crc32_keys')
            identity = (event['sim_run_id'], event['event_id'], event['revision'])
            stable = {k: v for k, v in event.items() if k not in ('ingested_at', 'processed_at')}
            digest = hashlib.sha256(json.dumps(stable, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            if identity in self.seen:
                if self.seen[identity] != digest:
                    raise RuntimeError('source_identity_reused_with_different_content')
                reason = 'duplicate'
            else:
                session = (event['sim_run_id'], event['asset_id'], event['trip_id'])
                now = datetime.fromisoformat(event['event_time'])
                last = self.matcher.last_seen.get(session)
                if last is not None and now <= last:
                    reason = 'late_or_equal_time_unsupported_revision'
                else:
                    result = self.matcher.match(event, processed_at)
                self.seen[identity] = digest
        if not replay:
            if result is not None:
                publish_confirmed(producer, output_topic, result)
                self.counts['published'] += 1
            else:
                self.counts['dropped'] += 1
                LOG.warning('matching_record_dropped reason=%s', reason)
            commit_confirmed(consumer, message)
            if result is not None:
                LOG.info('matched_position_output_confirmed status=%s', result['payload']['match_status'])
        self.next_offset += 1
        if replay and self.next_offset == self.committed_next:
            LOG.info('matching_replay_complete partition=%s records=%s', self.partition, self.next_offset)
        return result


def topic_layout(client, input_topic, output_topic):
    metadata = ensure_topics(client, [input_topic, output_topic])
    counts = []
    for name in (input_topic, output_topic):
        partitions = set(metadata.topics[name].partitions)
        if not partitions or partitions != set(range(len(partitions))):
            raise RuntimeError('matching_invalid_partition_layout')
        counts.append(len(partitions))
    return tuple(counts)


def run_kafka(env):
    from confluent_kafka import Consumer, Producer, TopicPartition, OFFSET_INVALID
    from confluent_kafka.admin import AdminClient
    config = settings(env)
    references, parameters = load_bundle()
    input_topic, output_topic = env['KAFKA_INPUT_TOPIC'], env['KAFKA_OUTPUT_TOPIC']
    layout = topic_layout(AdminClient(config), input_topic, output_topic)
    group = matching_group(env['KAFKA_CONSUMER_GROUP'], input_topic, output_topic, references, parameters, layout)
    consumer = Consumer({**config, 'group.id': group, 'enable.auto.commit': False,
                         'enable.auto.offset.store': False, 'allow.auto.create.topics': False,
                         'auto.offset.reset': 'error', 'max.poll.interval.ms': 120000})
    producer = Producer({**config, 'enable.idempotence': True, 'delivery.timeout.ms': 10000,
                         'partitioner': 'consistent', 'queue.buffering.max.messages': 1000})
    runtimes = {}
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    def check_layout(client):
        if topic_layout(client, input_topic, output_topic) != layout:
            raise RuntimeError('matching_partition_layout_changed; restart_with_verified_history')

    def assigned(client, partitions):
        check_layout(client)
        # Full assignment is rebuilt under the classic eager group protocol.
        if (not partitions or len({p.partition for p in partitions}) != len(partitions)
                or any(p.topic != input_topic or not 0 <= p.partition < layout[0] for p in partitions)):
            raise RuntimeError('matching_invalid_assignment')
        committed = client.committed(partitions, timeout=10)
        offsets = {(p.topic, p.partition): p for p in committed}
        rebuilt = {}
        for p in partitions:
            tp = TopicPartition(input_topic, p.partition)
            low, high = client.get_watermark_offsets(tp, timeout=10, cached=False)
            offset = offsets.get((input_topic, p.partition))
            if offset is None or offset.error is not None:
                raise RuntimeError('matching_committed_offset_unavailable')
            target = 0 if offset.offset == OFFSET_INVALID else offset.offset
            ReplayMatcher.check_history(low, high, target)
            rebuilt[p.partition] = ReplayMatcher(references, parameters, target,
                                                partition=p.partition, partition_count=layout[0])
        runtimes.clear()
        runtimes.update(rebuilt)
        client.assign([TopicPartition(input_topic, p.partition, 0) for p in partitions])
        for partition, runtime in sorted(runtimes.items()):
            LOG.info('matching_assigned partition=%s replay_until_offset=%s effective_group=%s',
                     partition, runtime.committed_next, group)

    def revoked(client, partitions):
        runtimes.clear()  # Synchronous commit after each new record; rebuild on assignment.

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        consumer.subscribe([input_topic], on_assign=assigned, on_revoke=revoked, on_lost=revoked)
        LOG.info('matcher_started input_partitions=%s output_partitions=%s; subscription_requested_not_readiness', *layout)
        heartbeat = time.monotonic()
        while not stopping:
            message = consumer.poll(1)
            if time.monotonic() - heartbeat >= 30:
                check_layout(consumer)
                for partition, runtime in sorted(runtimes.items()):
                    low, high = consumer.get_watermark_offsets(TopicPartition(input_topic, partition), timeout=10, cached=False)
                    ReplayMatcher.check_history(low, high, runtime.committed_next)
                    LOG.info('matcher_heartbeat partition=%s next_offset=%s counts=%s', partition, runtime.next_offset, runtime.counts)
                if not runtimes:
                    LOG.info('matcher_heartbeat awaiting_assignment')
                heartbeat = time.monotonic()
            if message is None:
                continue
            if message.error():
                LOG.error('matching_poll_error code=%s', error_label(message.error()))
                raise RuntimeError('matching_poll_failed')
            runtime = runtimes.get(message.partition())
            if runtime is None or message.topic() != input_topic:
                raise RuntimeError('matching_record_without_assignment')
            runtime.handle(message, consumer, producer, output_topic, utc_text(datetime.now(timezone.utc)))
    finally:
        producer.flush(15)
        consumer.close()


def main():
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s', stream=sys.stdout)
    try:
        run_kafka(os.environ)
    except Exception as error:
        LOG.error('matcher_failed type=%s', type(error).__name__)
        if isinstance(error, ConfigurationError):
            LOG.error('%s', error)
        # These are application-authored fixed diagnostics, not broker messages.
        if isinstance(error, (RuntimeError, ValueError)) and error.args and (str(error).startswith(('matching_', 'matcher_', 'source_identity_'))
                or str(error) in {'required_topic_unavailable', 'input_offset_commit_unconfirmed'}):
            LOG.error('%s', str(error))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
