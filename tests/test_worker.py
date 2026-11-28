import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from adapters.condense.worker import handle_message, normalize, settings
from sim.generate import positions


class WorkerTests(unittest.TestCase):
    def setUp(self):
        config = json.loads((Path(__file__).parents[1] / "sim/scenarios/highway.json").read_text())
        self.event = next(positions(config, 1, "worker-test", "2026-11-28T06:00:00.000Z"))

    def test_normalization_preserves_identity_time_and_input(self):
        original = copy.deepcopy(self.event)
        result = normalize(self.event)
        self.assertEqual(original, self.event)
        self.assertEqual(result["event_id"], original["event_id"])
        self.assertEqual(result["event_time"], original["event_time"])
        self.assertAlmostEqual(result["payload"]["speed_mps"], original["payload"]["speed_kmh"] / 3.6)

    def test_commit_follows_delivery_confirmation(self):
        sequence = []
        producer, consumer, message = Mock(), Mock(), Mock()
        message.value.return_value = json.dumps(self.event).encode()
        producer.produce.side_effect = lambda *a, **kw: (sequence.append("produce"), kw["on_delivery"](None, None))
        producer.flush.return_value = 0
        consumer.commit.side_effect = lambda **kw: sequence.append("commit")
        self.assertTrue(handle_message(message, consumer, producer, "team.norm.events"))
        self.assertEqual(sequence, ["produce", "commit"])

    def test_failed_delivery_does_not_commit(self):
        producer, consumer, message = Mock(), Mock(), Mock()
        message.value.return_value = json.dumps(self.event).encode()
        producer.flush.return_value = 1
        with self.assertRaises(RuntimeError):
            handle_message(message, consumer, producer, "team.norm.events")
        consumer.commit.assert_not_called()

    def test_invalid_input_is_dropped_without_publish(self):
        producer, consumer, message = Mock(), Mock(), Mock()
        message.value.return_value = b'{"wrong": true}'
        self.assertFalse(handle_message(message, consumer, producer, "team.norm.events"))
        producer.produce.assert_not_called()
        consumer.commit.assert_called_once()

    def test_configuration_requires_prefix_and_distinct_topics(self):
        env = {"KAFKA_BOOTSTRAP_SERVERS": "broker:9092", "KAFKA_SECURITY_PROTOCOL": "PLAINTEXT",
               "KAFKA_TOPIC_PREFIX": "assigned.", "KAFKA_INPUT_TOPIC": "assigned.raw",
               "KAFKA_OUTPUT_TOPIC": "assigned.norm", "KAFKA_CONSUMER_GROUP": "assigned.normalizer"}
        self.assertEqual(settings(env)["security.protocol"], "PLAINTEXT")
        env["KAFKA_OUTPUT_TOPIC"] = "other.norm"
        with self.assertRaises(ValueError):
            settings(env)
