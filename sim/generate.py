"""Deterministic event-time synthetic highway drive; JSONL transport only."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import heapq
import json
import math
from pathlib import Path
import random

from core.events import utc_text, validate_position
from core.contracts import validate

EARTH_RADIUS_M = 6371008.8  # Mean spherical Earth radius; simulation geometry only.


def coordinate(config, distance_m):
    latitude = config["origin_latitude"]
    longitude = config["origin_longitude"] + math.degrees(
        distance_m / (EARTH_RADIUS_M * math.cos(math.radians(latitude))))
    return latitude, longitude


def check_config(config):
    for key in ("sample_interval_s", "cruise_speed_kmh", "slow_speed_kmh"):
        if not math.isfinite(config[key]) or config[key] <= 0:
            raise ValueError(f"{key} must be finite and positive")
    if type(config["vehicle_count"]) is not int or not 1 <= config["vehicle_count"] <= 100:
        raise ValueError("vehicle_count must be 1..100 for dry run")
    if not config["segments"] or any(x["length_m"] <= 0 for x in config["segments"]):
        raise ValueError("positive segment lengths required")
    if config["vehicle_departure_gap_s"] < 0 or config["speed_noise_kmh"] < 0:
        raise ValueError("negative gap/noise")
    if config["speed_noise_kmh"] >= min(config["cruise_speed_kmh"], config["slow_speed_kmh"]):
        raise ValueError("noise must not permit zero/negative speed")
    if len({x["segment_id"] for x in config["segments"]}) != len(config["segments"]):
        raise ValueError("duplicate segment IDs")
    if any(x["true_quality"] not in {"good", "poor"} for x in config["segments"]):
        raise ValueError("S1 supports good/poor only")


def drive(config, vehicle_index, seed, run_id, emitted_at):
    rng = random.Random(f"{seed}:{vehicle_index}")
    start = datetime.fromisoformat(config["start_time"].replace("Z", "+00:00"))
    if start.tzinfo != timezone.utc:
        raise ValueError("scenario start must be UTC")
    asset = f"TRUCK_{vehicle_index + 1:03}"
    elapsed = vehicle_index * config["vehicle_departure_gap_s"]
    progress = 0.0
    sequence = 0
    for segment in config["segments"]:
        end = progress + segment["length_m"]
        while progress < end - 1e-7:
            speed = (config["slow_speed_kmh"] if segment["true_quality"] == "poor"
                     else config["cruise_speed_kmh"]) + rng.uniform(
                         -config["speed_noise_kmh"], config["speed_noise_kmh"])
            event_time = utc_text(start + timedelta(seconds=elapsed))
            lat, lon = coordinate(config, progress)
            event = {
                "schema_version": "1.0", "event_type": "position",
                "event_id": hashlib.sha256(f"{run_id}:{asset}:{sequence}".encode()).hexdigest(),
                "sim_run_id": run_id, "producer_id": "configure26-simulator",
                "asset_id": asset, "asset_type": "heavy_vehicle", "asset_class": "heavy",
                "trip_id": f"{run_id}:{asset}:trip1", "device_id": f"TCU_{vehicle_index + 1:03}",
                "timestamp": event_time, "event_time": event_time,
                "ingested_at": emitted_at, "processed_at": emitted_at, "revision": 1,
                "payload": {"latitude": lat, "longitude": lon, "speed_kmh": speed,
                            "heading_deg": 90.0, "ignition_on": True,
                            "odometer_km": progress / 1000},
            }
            yield validate_position(event)
            # Shorten the final step to hit each boundary without teleporting.
            duration = min(config["sample_interval_s"], (end - progress) / (speed / 3.6))
            progress += speed / 3.6 * duration
            elapsed += duration
            sequence += 1


def positions(config, seed, run_id, emitted_at):
    check_config(config)
    streams = [drive(config, i, seed, run_id, emitted_at)
               for i in range(config["vehicle_count"])]
    yield from heapq.merge(*streams, key=lambda e: (e["event_time"], e["asset_id"]))


def public_segments(config, run_id="reference-fixture", emitted_at=None):
    offset = 0
    for index, segment in enumerate(config["segments"]):
        event = {
            "schema_version": "1.0", "event_type": "reference_segment",
            "event_id": hashlib.sha256(f"{run_id}:reference:{segment['segment_id']}:east".encode()).hexdigest(),
            "sim_run_id": run_id, "producer_id": "configure26-reference",
            "event_time": config["start_time"], "ingested_at": emitted_at or config["start_time"],
            "processed_at": emitted_at or config["start_time"], "revision": 1,
            "segment_id": segment["segment_id"], "direction_id": "east",
            "payload": {"geometry_version": "synthetic-highway-v1", "coordinate_order": "latitude,longitude",
                "crs": "EPSG:4326", "from_node": f"node-{index}", "to_node": f"node-{index+1}",
                "next_segments": [{"segment_id": config["segments"][index+1]["segment_id"], "direction_id": "east"}]
                    if index+1 < len(config["segments"]) else [],
                "road_type": "highway", "length_km": segment["length_m"] / 1000,
                "polyline": [list(coordinate(config, offset)), list(coordinate(config, offset + segment["length_m"]))],
                "gradient_pct": None, "tangent_method": "projected_local_leg"}}
        yield validate(event, "reference_segment")
        offset += segment["length_m"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=Path(__file__).parent / "scenarios/highway.json")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.scenario.read_text())
    check_config(config)
    emitted = utc_text(datetime.now(timezone.utc))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    paths = [args.output_dir / name for name in ("positions.jsonl", "segments.jsonl", "ground_truth.jsonl", "manifest.json")]
    if any(path.exists() for path in paths):
        parser.error("output files already exist; choose a fresh output directory")
    count = 0
    with paths[0].open("x") as stream:
        for event in positions(config, args.seed, args.run_id, emitted):
            stream.write(json.dumps(event, allow_nan=False) + "\n")
            count += 1
    with paths[1].open("x") as stream:
        for segment in public_segments(config, args.run_id, emitted):
            stream.write(json.dumps(segment) + "\n")
    with paths[2].open("x") as stream:
        for segment in config["segments"]:
            stream.write(json.dumps({"segment_id": segment["segment_id"], "true_quality": segment["true_quality"],
                "scenario_id": config["scenario_id"], "sim_run_id": args.run_id, "event_time": config["start_time"]}) + "\n")
    paths[3].write_text(json.dumps({"mode": "offline_dry_run", "run_id": args.run_id, "seed": args.seed,
        "position_count": count, "emitted_at": emitted, "scenario": config}, indent=2) + "\n")
    print(f"Generated {count} positions; geometry and evaluation-only truth are separate. No Kafka events sent.")


if __name__ == "__main__":
    main()
