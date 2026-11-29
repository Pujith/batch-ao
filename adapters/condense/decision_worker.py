"""Route cost and SLA stage (role `decide`): matched positions + RQI + hardcoded delivery jobs -> route_costs and alerts.

Two input topics, one output topic keyed by job_id. Jobs are fixtures in config/jobs.four-trucks.dev.json (no job topic): each starts
with its vehicle's first matched position of a run. State is rebuilt on every start by reading the retained
input from the first available offset; records before the end offsets seen at start only rebuild state and
publish nothing, so a restart never re-floods history. After that every due evaluation is published with
delivery confirmation. No offsets are committed (nothing to resume: the state is a pure function of the
retained input). Outputs are at least once; consumers upsert by (run, job_id) and the greatest revision, and
revisions derive from the scenario clock, so a replay reproduces the same identities.
Prototype limits: needs the input history inside topic retention (a job's window counts from its vehicle's first
matched position, so a rebuild without that position would shift it), one replica, ordered state is not guaranteed across topics during rebuild
(the planner keeps latest-by-revision, so this only affects which evidence a first evaluation sees).
"""
from datetime import datetime, timezone
from importlib.resources import files
import json
import logging
import os
import signal
import time

from adapters.condense.kafka_config import check_resources, connection_settings, error_label
from core.events import utc_text
from core.routing import RoutePlanner, check_config, lengths_from

LOG = logging.getLogger(__name__)
INPUTS = ('KAFKA_INPUT_TOPIC', 'KAFKA_RQI_TOPIC')


def load_parameters(env):
    """Only the explicit development profile is usable; the production file is all null."""
    name = 'routing.dev.json' if env.get('ROAD_QI_ROUTING_PROFILE') == 'proposed-dev' else 'routing.json'
    return check_config(json.loads(files('config').joinpath(name).read_text()))


def load_planner(env):
    refs = json.loads(files('config').joinpath('reference-segments.dev.json').read_text())
    network = json.loads(files('config').joinpath('route-network.dev.json').read_text())
    jobs = json.loads(files('config').joinpath('jobs.four-trucks.dev.json').read_text())  # PROPOSED fixtures, dev profile only
    return RoutePlanner(lengths_from(refs, network), load_parameters(env), jobs)


def topics(env):
    names = (*INPUTS, 'KAFKA_OUTPUT_TOPIC', 'KAFKA_CONSUMER_GROUP')
    check_resources(env, names)
    chosen = [env[n] for n in (*INPUTS, 'KAFKA_OUTPUT_TOPIC')]
    if len(set(chosen)) != len(chosen):
        raise ValueError('decision_topics_must_be_distinct')
    return [env[n] for n in INPUTS], env['KAFKA_OUTPUT_TOPIC']


def publish_confirmed(producer, topic, event):
    result = []
    producer.produce(topic, key=event['job_id'].encode(), value=json.dumps(event, allow_nan=False).encode(),
                     on_delivery=lambda error, message: result.append(error))
    if producer.flush(15) or not result or result[0] is not None:
        raise RuntimeError('decision_output_unconfirmed')


class DecisionRunner:
    def __init__(self, planner, producer, sink, catchup):
        self.planner, self.producer, self.sink, self.catchup = planner, producer, sink, dict(catchup)
        self.received = self.replayed = self.dropped = self.published = 0

    def handle(self, message, now):
        topic, partition = message.topic(), message.partition()
        replay = message.offset() < self.catchup.get((topic, partition), 0)
        try:
            event = json.loads(message.value())
            outputs = self.planner.handle(event, now, emit=not replay)
        except (ValueError, TypeError, KeyError, AttributeError):
            self.dropped += 1  # category only: never log payloads
            LOG.warning('decision_record_dropped reason=invalid_input')
            return
        if replay:
            self.replayed += 1
            return
        self.received += 1
        for output in outputs:
            publish_confirmed(self.producer, self.sink, output)
            self.published += 1
            LOG.info('decision_output_confirmed type=%s job=%s revision=%s', output['event_type'], output['job_id'], output['revision'])


def run(env, consumer_factory=None, producer_factory=None, stopped=lambda: False, sleep=time.sleep):
    from confluent_kafka import TopicPartition
    inputs, sink = topics(env)
    config = connection_settings(env)
    planner = load_planner(env)
    if consumer_factory is None:
        from confluent_kafka import Consumer
        consumer_factory = lambda cfg: Consumer(cfg)  # noqa: E731
    if producer_factory is None:
        from confluent_kafka import Producer
        producer_factory = lambda cfg: Producer(cfg)  # noqa: E731
    consumer = consumer_factory({**config, 'group.id': env['KAFKA_CONSUMER_GROUP'], 'enable.auto.commit': False,
                                 'auto.offset.reset': 'earliest', 'allow.auto.create.topics': False})
    producer = producer_factory({**config, 'enable.idempotence': True, 'delivery.timeout.ms': 10000})
    try:
        md = consumer.list_topics(timeout=10)
        parts, catchup = [], {}
        for topic in (*inputs, sink):
            t = md.topics.get(topic)
            if t is None or t.error is not None:
                raise RuntimeError('decision_required_topic_unavailable')
        for topic in inputs:
            for pid in md.topics[topic].partitions:
                low, high = consumer.get_watermark_offsets(TopicPartition(topic, pid), timeout=10)
                parts.append(TopicPartition(topic, pid, low))
                catchup[(topic, pid)] = high
                if low > 0:
                    LOG.warning('decision_partial_history topic_role=%s partition=%s first_offset=%s', inputs.index(topic), pid, low)
        consumer.assign(parts)
        runner = DecisionRunner(planner, producer, sink, catchup)
        LOG.info('decision_started inputs=%s partitions=%s rebuild_until=%s', len(inputs), len(parts), sum(catchup.values()))
        beat = time.monotonic()
        while not stopped():
            message = consumer.poll(1)
            if time.monotonic() - beat >= 30:
                LOG.info('decision_heartbeat replayed=%s received=%s published=%s dropped=%s counts=%s', runner.replayed,
                         runner.received, runner.published, runner.dropped, dict(planner.counts))
                beat = time.monotonic()
            if message is None:
                continue
            if message.error():
                LOG.error('decision_poll_error code=%s', error_label(message.error()))
                raise RuntimeError('decision_poll_failed')
            runner.handle(message, utc_text(datetime.now(timezone.utc)))
        return runner
    finally:
        producer.flush(15)
        consumer.close()


def main():
    import sys
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s', stream=sys.stdout)
    state = {'stop': False}
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *a: state.update(stop=True))
    try:
        run(os.environ, stopped=lambda: state['stop'])
    except Exception as error:
        # No raw exceptions, payloads, broker strings or credential values.
        LOG.error('decision_failed type=%s', type(error).__name__)
        if str(error).startswith(('decision_', 'routing_', 'missing environment', 'KAFKA_')):
            LOG.error('%s', error)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
