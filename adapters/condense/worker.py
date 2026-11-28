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

from core.events import utc_text, validate_position
from core.contracts import validate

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
    required = ("KAFKA_BOOTSTRAP_SERVERS", "KAFKA_SECURITY_PROTOCOL", "KAFKA_TOPIC_PREFIX",
                "KAFKA_INPUT_TOPIC", "KAFKA_OUTPUT_TOPIC", "KAFKA_CONSUMER_GROUP")
    missing = [key for key in required if not env.get(key, "").strip()]
    if missing:
        raise ValueError("missing environment variable names: " + ", ".join(missing))
    prefix = env["KAFKA_TOPIC_PREFIX"]
    for key in ("KAFKA_INPUT_TOPIC", "KAFKA_OUTPUT_TOPIC", "KAFKA_CONSUMER_GROUP"):
        if not env[key].startswith(prefix):
            raise ValueError(f"{key} must start with assigned prefix")
    if env["KAFKA_INPUT_TOPIC"] == env["KAFKA_OUTPUT_TOPIC"]:
        raise ValueError("input and output must differ to avoid feedback loop")
    protocol = env["KAFKA_SECURITY_PROTOCOL"]
    if protocol not in {"PLAINTEXT", "SSL", "SASL_PLAINTEXT", "SASL_SSL"}:
        raise ValueError("unsupported security protocol")
    config = {"bootstrap.servers": env["KAFKA_BOOTSTRAP_SERVERS"], "security.protocol": protocol}
    if protocol.startswith("SASL"):
        for name in ("KAFKA_SASL_MECHANISM", "KAFKA_SASL_USERNAME", "KAFKA_SASL_PASSWORD"):
            if not env.get(name):
                raise ValueError(f"missing environment variable name: {name}")
        config.update({"sasl.mechanism": env["KAFKA_SASL_MECHANISM"],
                       "sasl.username": env["KAFKA_SASL_USERNAME"],
                       "sasl.password": env["KAFKA_SASL_PASSWORD"]})
    if env.get("KAFKA_SSL_CA_LOCATION"):
        config["ssl.ca.location"] = env["KAFKA_SSL_CA_LOCATION"]
    return config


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
        consumer.commit(message=message, asynchronous=False)
        return False
    publish_confirmed(producer, output_topic, event)
    consumer.commit(message=message, asynchronous=False)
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
                         "queue.buffering.max.messages": 1000})
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        consumer.subscribe([os.environ["KAFKA_INPUT_TOPIC"]])
        LOG.info("normalizer_started")
        while not stopping:
            message = consumer.poll(1)
            if message is None:
                continue
            if message.error():
                LOG.warning("kafka_poll_error")
                continue
            handle_message(message, consumer, producer, os.environ["KAFKA_OUTPUT_TOPIC"])
    finally:
        producer.flush(15)
        consumer.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("kafka", "stdio"), default="kafka")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        if args.mode == "stdio":
            for line in sys.stdin:
                print(json.dumps(normalize(json.loads(line)), allow_nan=False))
        else:
            run_kafka()
    except Exception:
        LOG.error("normalizer_failed; inspect configuration/connectivity without exposing secrets")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
