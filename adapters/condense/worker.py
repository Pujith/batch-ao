"""First Condense container: validate position input and publish normalized JSON.

This is a standard Kafka process, not an assumed proprietary Condense SDK.
It has no road-scoring state. Delivery is at least once, not exactly once.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import logging
import os
import signal
import sys
import time

from core.events import utc_text, validate_position
from core.contracts import validate

from adapters.condense.kafka_config import check_resources, connection_settings, error_label, commit_confirmed, ConfigurationError, ensure_topics

LOG = logging.getLogger(__name__)


def normalize(event):
    if not isinstance(event, dict):
        raise ValueError("expected object")
    validate_position(event)
    output = deepcopy(event)
    now = utc_text(datetime.now(timezone.utc))
    output["ingested_at"] = now
    output["processed_at"] = now
    output["source_producer_id"] = event["producer_id"]
    output["source_event_ids"] = [event["event_id"]]
    output["producer_id"] = "road-qi-normalizer"
    output["algo_version"] = "normalize-v1"
    output["payload"]["speed_mps"] = output["payload"]["speed_kmh"] / 3.6
    return validate(output, "normalized_position")


def settings(env):
    check_resources(env, ('KAFKA_INPUT_TOPIC', 'KAFKA_OUTPUT_TOPIC', 'KAFKA_CONSUMER_GROUP'))
    if env['KAFKA_INPUT_TOPIC'] == env['KAFKA_OUTPUT_TOPIC']:
        raise ConfigurationError('input and output must differ to avoid feedback loop')
    return connection_settings(env)


def publish_confirmed(producer, topic, event):
    results = []
    producer.produce(topic, key=event["asset_id"].encode(),
                     value=json.dumps(event, allow_nan=False).encode(),
                     on_delivery=lambda error, message: results.append(error))
    remaining = producer.flush(15)
    if remaining or not results or results[0] is not None:
        raise RuntimeError("output delivery unconfirmed; input offset must not advance")


def handle_message(message, consumer, producer, output_topic):
    try:
        event = normalize(json.loads(message.value()))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        # Deliberate invalid-message policy for the spike: count/log and drop.
        # Never log the actual event, broker credentials or raw exception text.
        LOG.warning("invalid_position_dropped")
        commit_confirmed(consumer, message)
        return False
    publish_confirmed(producer, output_topic, event)
    commit_confirmed(consumer, message)
    LOG.info("position_output_confirmed")
    return True


def run_kafka():
    config = settings(os.environ)
    from confluent_kafka import Consumer, Producer
    consumer = Consumer({**config, "group.id": os.environ["KAFKA_CONSUMER_GROUP"],
                         "enable.auto.commit": False, "enable.auto.offset.store": False,
                         "auto.offset.reset": "earliest", "allow.auto.create.topics": False,
                         "max.poll.interval.ms": 120000})
    producer = Producer({**config, "enable.idempotence": True, "delivery.timeout.ms": 10000,
                         "partitioner": "consistent", "queue.buffering.max.messages": 1000})
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        ensure_topics(consumer, [os.environ["KAFKA_INPUT_TOPIC"], os.environ["KAFKA_OUTPUT_TOPIC"]])
        consumer.subscribe([os.environ["KAFKA_INPUT_TOPIC"]])
        LOG.info("normalizer_started; subscription_requested_not_readiness")
        counts = {"in": 0, "out": 0, "dropped": 0}
        heartbeat = time.monotonic()
        while not stopping:
            message = consumer.poll(1)
            if time.monotonic() - heartbeat >= 30:
                LOG.info("normalizer_heartbeat in=%s out=%s dropped=%s", counts['in'], counts['out'], counts['dropped'])
                heartbeat = time.monotonic()
            if message is None:
                continue
            if message.error():
                LOG.warning("kafka_poll_error code=%s", error_label(message.error()))
                continue
            counts['in'] += 1
            success = handle_message(message, consumer, producer, os.environ["KAFKA_OUTPUT_TOPIC"])
            counts['out' if success else 'dropped'] += 1
    finally:
        producer.flush(15)
        consumer.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("kafka", "stdio"), default="kafka")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s",
                        stream=sys.stderr if args.mode == "stdio" else sys.stdout)
    try:
        if args.mode == "stdio":
            for line in sys.stdin:
                print(json.dumps(normalize(json.loads(line)), allow_nan=False))
        else:
            run_kafka()
    except Exception as error:
        LOG.error("normalizer_failed type=%s; inspect configuration/connectivity", type(error).__name__)
        if isinstance(error, ConfigurationError):
            LOG.error("%s", error)
        elif isinstance(error, RuntimeError) and str(error) in {"required_topic_unavailable", "input_offset_commit_unconfirmed", "output delivery unconfirmed; input offset must not advance"}:
            LOG.error("%s", error)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
