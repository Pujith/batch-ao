import copy
from datetime import datetime
import json
from pathlib import Path
import unittest

from core.events import validate_position
from sim.generate import positions, public_segments


class SimulatorTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((Path(__file__).parents[1] / "sim/scenarios/highway.json").read_text())
        self.emitted = "2026-11-28T06:00:00.000Z"
        self.events = list(positions(self.config, 42, "test-run", self.emitted))

    def test_deterministic_and_ordered_unique_events(self):
        self.assertEqual(self.events, list(positions(self.config, 42, "test-run", self.emitted)))
        self.assertEqual(len(self.events), len({e["event_id"] for e in self.events}))
        self.assertEqual([e["event_time"] for e in self.events], sorted(e["event_time"] for e in self.events))
        rerun = list(positions(self.config, 42, "different-run", self.emitted))
        self.assertTrue({e["event_id"] for e in self.events}.isdisjoint(e["event_id"] for e in rerun))

    def test_cruise_drop_recovery_and_progress_consistency(self):
        vehicle = [e for e in self.events if e["asset_id"] == "TRUCK_001"]
        for event in vehicle:
            distance = event["payload"]["odometer_km"]
            low, high = (24, 26) if 1 <= distance < 3 else (89, 91)
            self.assertGreaterEqual(event["payload"]["speed_kmh"], low)
            self.assertLessEqual(event["payload"]["speed_kmh"], high)
        for a, b in zip(vehicle, vehicle[1:]):
            duration = (datetime.fromisoformat(b["event_time"]) - datetime.fromisoformat(a["event_time"])).total_seconds()
            actual_m = (b["payload"]["odometer_km"] - a["payload"]["odometer_km"]) * 1000
            self.assertAlmostEqual(actual_m, a["payload"]["speed_kmh"] / 3.6 * duration, delta=.03)

    def test_truth_is_not_an_inference_input(self):
        for segment in public_segments(self.config):
            self.assertNotIn("true_quality", segment)
        for event in self.events:
            self.assertNotIn("true_quality", event["payload"])
            self.assertNotIn("segment_id", event["payload"])

    def test_invalid_values_and_config_are_rejected(self):
        invalid = copy.deepcopy(self.events[0])
        invalid["payload"]["speed_kmh"] = float("nan")
        with self.assertRaises(ValueError):
            validate_position(invalid)
        config = copy.deepcopy(self.config)
        config["sample_interval_s"] = 0
        with self.assertRaises(ValueError):
            list(positions(config, 42, "bad", self.emitted))


if __name__ == "__main__":
    unittest.main()
