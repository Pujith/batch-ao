"""Kafka matching with fail-closed, retained-input reconstruction on assignment.

Single-partition ordered prototype. Replays committed input without republishing;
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

from adapters.condense.worker import publish_confirmed, settings
from adapters.condense.kafka_config import ensure_topics, error_label, commit_confirmed, ConfigurationError
from core.contracts import validate
from core.events import utc_text
from core.matching import DirectedMatcher, MatchConfig

LOG = logging.getLogger(__name__)


def load_bundle():
    references = json.loads(files('config').joinpath('reference-segments.dev.json').read_text())
    config = MatchConfig(**json.loads(files('config').joinpath('matching.dev.json').read_text()))
    return references, config


def matching_group(base, input_topic, output_topic, references, config):
    from dataclasses import asdict
    material = dict(input=input_topic, output=output_topic, references=references,
                    config=asdict(config), algorithm='ordered-replay-match-v1')
    fingerprint = hashlib.sha256(json.dumps(material, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:12]
    return base + '-' + fingerprint


class ReplayMatcher:
    """Replay one uncompacted partition from offset zero to committed-next offset.

    No checkpoints on ephemeral disk. If Kafka history is truncated, stop rather
    than treating missing observations as a fresh match. Total state is bounded
    by max_records; exceeding the bound requires an explicit new demo topic/run
    deployment plan, never silent eviction.
    """
    def __init__(self, references, config, committed_next=0, max_records=100000):
        if type(committed_next) is not int or committed_next < 0:
            raise ValueError('invalid committed offset')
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
        if message.partition() != 0 or message.offset() != self.next_offset:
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
            LOG.info('matching_replay_complete records=%s', self.next_offset)
        return result


def run_kafka(env):
    from confluent_kafka import Consumer, Producer, TopicPartition, OFFSET_INVALID
    config = settings(env)
    references, parameters = load_bundle()
    input_topic, output_topic = env['KAFKA_INPUT_TOPIC'], env['KAFKA_OUTPUT_TOPIC']
    group = matching_group(env['KAFKA_CONSUMER_GROUP'], input_topic, output_topic, references, parameters)
    consumer = Consumer({**config, 'group.id': group, 'enable.auto.commit': False,
                         'enable.auto.offset.store': False, 'allow.auto.create.topics': False,
                         'auto.offset.reset': 'error', 'max.poll.interval.ms': 120000})
    producer = Producer({**config, 'enable.idempotence': True, 'delivery.timeout.ms': 10000,
                         'queue.buffering.max.messages': 1000})
    runtime = None
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    def assigned(client, partitions):
        nonlocal runtime
        if len(partitions) != 1 or partitions[0].topic != input_topic or partitions[0].partition != 0:
            raise RuntimeError('matching_requires_single_partition_assignment')
        ensure_topics(client, [input_topic, output_topic], one_partition=True)
        tp = TopicPartition(input_topic, 0)
        low, high = client.get_watermark_offsets(tp, timeout=10, cached=False)
        committed = client.committed([tp], timeout=10)[0]
        if committed.error is not None:
            raise RuntimeError('matching_committed_offset_unavailable')
        # OFFSET_INVALID (-1001) means this is a new group.
        target = 0 if committed.offset == OFFSET_INVALID else committed.offset
        ReplayMatcher.check_history(low, high, target)
        runtime = ReplayMatcher(references, parameters, target)
        client.assign([TopicPartition(input_topic, 0, 0)])
        LOG.info('matching_assigned replay_until_offset=%s effective_group=%s', target, group)

    def revoked(client, partitions):
        nonlocal runtime
        runtime = None  # Last processed new input was synchronously committed.

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        ensure_topics(consumer, [input_topic, output_topic], one_partition=True)
        consumer.subscribe([input_topic], on_assign=assigned, on_revoke=revoked, on_lost=revoked)
        LOG.info('matcher_started; subscription_requested_not_readiness')
        heartbeat = time.monotonic()
        while not stopping:
            message = consumer.poll(1)
            if time.monotonic() - heartbeat >= 30:
                if runtime is not None:
                    low, high = consumer.get_watermark_offsets(TopicPartition(input_topic, 0), timeout=10, cached=False)
                    ReplayMatcher.check_history(low, high, runtime.committed_next)
                    LOG.info('matcher_heartbeat next_offset=%s counts=%s', runtime.next_offset, runtime.counts)
                else:
                    LOG.info('matcher_heartbeat awaiting_assignment')
                heartbeat = time.monotonic()
            if message is None:
                continue
            if message.error():
                LOG.error('matching_poll_error code=%s', error_label(message.error()))
                raise RuntimeError('matching_poll_failed')
            if runtime is None:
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
        if isinstance(error, (RuntimeError, ValueError)) and error.args and str(error).startswith(('matching_', 'matcher_', 'source_identity_')):
            LOG.error('%s', str(error))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
