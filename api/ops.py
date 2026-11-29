"""Phase 2 and 3 views: routes, deliveries, vehicle health, idle, truth comparison.

Everything labelled MOCK is invented fixture logic that stands in for Condense stages that do not
exist yet (route cost, SLA, health join, idle). It follows spec 5.4 to 5.7 and 7.9/7.10 so the UI can be
built now; the real stages replace these functions without UI changes. Constants marked PROPOSED are
development proposals, not validated thresholds. Nothing here runs in Kafka mode except the truth view.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
TRUTH_PATH = ROOT / "sim" / "scenarios" / "highway.json"

# ---- PROPOSED mock parameters (not validated) ------------------------------------------------
SPEED_BY_CLASS = {"good": 85.0, "degraded": 65.0, "poor": 25.0}  # observed moving km/h
FREEFLOW_PRIOR_KMH = 60.0  # flagged assumption, used only where no class is known
FUEL_LPH = {"heavy": 18.0, "light": 8.0}
IDLE_LPH = {"heavy": 3.0, "light": 1.5}
WEAR_PER_KM = {"good": 0.010, "degraded": 0.020, "poor": 0.050}  # brake pad wear percent per km
ROUGHNESS = {"good": 0.0, "degraded": 0.5, "poor": 1.0}
WEIGHTS = {"eta": 0.35, "fuel": 0.10, "wear": 0.15, "rqi": 0.25, "sla": 0.15}
SCALES = {"eta_s": 600.0, "fuel_l": 2.0, "wear": 0.2, "road_km": 2.0}
URGENCY = {"urgent": 1.3, "standard": 1.0}
CARGO = {"fragile": 1.5, "standard": 1.0}
SLA_BUFFER_S = 300.0
IDLE_MIN_S = 300.0
THRESHOLDS = {  # (warning, critical) Celsius
    "engine_temp_c": (105, 120), "coolant_temp_c": (100, 110), "oil_temp_c": (120, 135),
    "brake_temp_front_c": (250, 300), "transmission_temp_c": (120, 135),
}
ALGO = "mock-ops-v0"


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------- truth (both modes)
def load_truth(path: Path = TRUTH_PATH) -> dict[str, str]:
    """Simulator truth for the demo panel only. Never used to colour roads or fed to the pipeline."""
    try:
        return {s["segment_id"]: s["true_quality"] for s in json.loads(path.read_text())["segments"]}
    except (OSError, ValueError, KeyError):
        return {}


def truth_panel(segments: list[dict[str, Any]], truth: dict[str, str]) -> dict[str, Any]:
    rows, correct, wrong, undetected = [], 0, 0, 0
    for s in segments:
        t = truth.get(s["segment_id"])
        if t is None:
            continue
        r = s["rqi"]
        detected = r["class"]
        if detected == "unknown":
            agrees, undetected = None, undetected + 1
        elif detected == t:
            agrees, correct = True, correct + 1
        else:
            agrees, wrong = False, wrong + 1
        rows.append({"segment_id": s["segment_id"], "true_quality": t, "detected_class": detected,
                     "freshness": r["freshness"], "agrees": agrees})
    return {"label": "Simulator truth, demo only. The pipeline never reads it and roads are never coloured from it.",
            "rows": rows, "summary": {"correct": correct, "wrong": wrong, "undetected": undetected, "total": len(rows)}}


# ------------------------------------------------------------------------------- MOCK: routes/jobs
HW_A = ["HW_APPROACH", "HW_SLOW", "HW_RECOVERY"]
HW_B = ["HW_APPROACH", "DETOUR_1", "DETOUR_2", "DETOUR_3", "HW_RECOVERY"]
JOB_SPECS = [
    {"job_id": "JOB_9920", "asset_id": "VAN_011", "driver_id": "DRV_407", "routes": {"R_A": HW_A, "R_B": HW_B},
     "planned": "R_A", "priority": "standard", "cargo": "fragile", "stop": 2, "stops": 12, "mode": "at_risk"},
    {"job_id": "JOB_9921", "asset_id": "TRUCK_001", "driver_id": "DRV_318", "routes": {"R_A": HW_A, "R_B": HW_B},
     "planned": "R_A", "priority": "urgent", "cargo": "standard", "stop": 5, "stops": 8, "mode": "late"},
    {"job_id": "JOB_9922", "asset_id": "VAN_021", "driver_id": "DRV_212",
     "routes": {"R_C": ["CITY_A", "CITY_B", "CITY_C", "CITY_D"]},
     "planned": "R_C", "priority": "standard", "cargo": "standard", "stop": 3, "stops": 6, "mode": "on_track"},
]


class World:
    """What the mock needs from main.py, passed in to avoid a circular import."""

    def __init__(self, seg: dict, rqi: Callable[[str, datetime], dict], fleet: Callable[[datetime], list],
                 circuit_of: Callable[[str], list[str]]):
        self.seg, self.rqi, self.fleet, self.circuit_of = seg, rqi, fleet, circuit_of


def _eval_route(w: World, now: datetime, route_id: str, seg_ids: list[str], v: dict, job: dict,
                window_end: datetime | None) -> dict[str, Any]:
    idx = seg_ids.index(v["segment_id"])
    legs, assumptions, unknown_km = [], [], 0.0
    eta = fuel = wear = pen = poor_km = km_total = 0.0
    classes, confs, ev_times, exp_times = [], [], [], []
    for k, sid in enumerate(seg_ids[idx:]):
        length_m = w.seg[sid]["length_m"] - (v["along_segment_m"] if k == 0 else 0.0)
        km = max(length_m, 0.0) / 1000
        rq = w.rqi(sid, now)
        cls = rq["class"]
        speed = SPEED_BY_CLASS.get(cls)
        if speed is None:
            speed = FREEFLOW_PRIOR_KMH
            unknown_km += km
            if "free-flow prior used for unknown roads" not in assumptions:
                assumptions.append("free-flow prior used for unknown roads")
        t_s = 3600 * km / speed
        eta += t_s
        fuel += FUEL_LPH[v["asset_class"]] * t_s / 3600
        if cls in WEAR_PER_KM:
            wear += km * WEAR_PER_KM[cls]
            pen += km * ROUGHNESS[cls]
        poor_km += km if cls == "poor" else 0.0
        km_total += km
        classes.append(cls)
        confs.append(rq["confidence"] or 0.0)
        if rq["last_evidence_at"]:
            ev_times.append(rq["last_evidence_at"])
        if rq["expires_at"]:
            exp_times.append(rq["expires_at"])
        legs.append({"segment_id": sid, "length_m": round(max(length_m, 0.0)), "class": cls})
    arrival = now + timedelta(seconds=eta)
    sla = _sla_status(arrival, window_end)
    sla_norm = {"late": 1.0, "at_risk": 0.5}.get(sla, 0.0)
    urg, cargo = URGENCY[job["priority"]], CARGO[job["cargo"]]
    comp = {
        "eta": WEIGHTS["eta"] * (eta / SCALES["eta_s"]) * urg,
        "fuel": WEIGHTS["fuel"] * (fuel / SCALES["fuel_l"]),
        "wear": WEIGHTS["wear"] * (wear / SCALES["wear"]),
        "road_quality": WEIGHTS["rqi"] * (pen / SCALES["road_km"]) * cargo,
        "sla": WEIGHTS["sla"] * sla_norm * urg,
    }
    order = ["good", "degraded", "unknown", "poor"]
    return {
        "route_id": route_id, "distance_km": round(km_total, 2), "eta_s": round(eta), "eta_min": round(eta / 60, 1),
        "projected_arrival": _iso(arrival), "sla_status": sla, "fuel_est_l": round(fuel, 2),
        "wear_est": round(wear, 3), "wear_unit": "brake_pad_wear_pct", "wear_cost_currency": None, "currency_code": None,
        "road_penalty_km": round(pen, 2), "poor_km": round(poor_km, 2), "unknown_distance_km": round(unknown_km, 2),
        "min_segment_class": max(classes, key=order.index), "confidence": round(min(confs), 2) if confs else None,
        "normalized_cost_components": {k: round(x, 4) for k, x in comp.items()}, "total_cost": round(sum(comp.values()), 4),
        "assumptions": assumptions + ["mock speeds per road class, not observed"], "legs": legs,
        "last_evidence_at": min(ev_times) if ev_times else None, "expires_at": min(exp_times) if exp_times else None,
        "freshness": "fresh" if ev_times else "unknown",
    }


def _sla_status(arrival: datetime, window_end: datetime | None) -> str:
    if window_end is None:
        return "unknown"
    if arrival > window_end:
        return "late"
    if arrival > window_end - timedelta(seconds=SLA_BUFFER_S):
        return "at_risk"
    return "on_track"


def mock_jobs(w: World, now: datetime) -> list[dict[str, Any]]:
    fleet = {v["asset_id"]: v for v in w.fleet(now)}
    out = []
    for js in JOB_SPECS:
        v = fleet.get(js["asset_id"])
        if v is None:
            continue
        planned = js["routes"][js["planned"]]
        if v["segment_id"] not in planned:
            continue  # vehicle is off the planned route: the real stage would flag off-route
        base = _eval_route(w, now, js["planned"], planned, v, js, None)
        offset = {"late": -90, "at_risk": 100, "on_track": 1800}[js["mode"]]  # fixture windows, stable statuses
        window_end = now + timedelta(seconds=base["eta_s"] + offset)
        cands = [_eval_route(w, now, rid, segs, v, js, window_end)
                 for rid, segs in js["routes"].items() if v["segment_id"] in segs]
        cands.sort(key=lambda r: r["total_cost"])
        cur = next(r for r in cands if r["route_id"] == js["planned"])
        best = cands[0]
        if len(cands) == 1:
            reason = "Only one route is still possible from the vehicle's current position."
        elif best["route_id"] == cur["route_id"]:
            reason = "The planned route has the lowest cost."
        else:
            reason = (f"{best['route_id']} arrives {(cur['eta_s'] - best['eta_s']) / 60:.1f} min earlier and avoids "
                      f"{cur['poor_km'] - best['poor_km']:.1f} km of poor road (mock speeds).")
        delay = max(0.0, (datetime.fromisoformat(cur["projected_arrival"].replace("Z", "+00:00")) - window_end).total_seconds())
        status = cur["sla_status"]
        suggestion = None
        if status != "on_track" and best["route_id"] != cur["route_id"]:
            suggestion = f"Switch to {best['route_id']}: {best['sla_status'].replace('_', ' ')} on arrival, {reason}"
        elif status != "on_track":
            suggestion = "No better route from here. Inform the customer; reordering stops is not built yet."
        out.append({
            "job_id": js["job_id"], "asset_id": js["asset_id"], "driver_id": js["driver_id"], "status": "active",
            "delivery_priority": js["priority"], "cargo_sensitivity": js["cargo"],
            "current_stop_sequence": js["stop"], "total_stops": js["stops"],
            "delivery_window_start": _iso(window_end - timedelta(hours=1)), "delivery_window_end": _iso(window_end),
            "planned_route_id": js["planned"], "projected_arrival": cur["projected_arrival"], "sla_status": status,
            "delay_estimate_s": round(delay), "sla_buffer_s": SLA_BUFFER_S, "suggestion": suggestion,
            "recommended_route_id": best["route_id"], "reason_summary": reason, "routes": cands,
            "generated_at": _iso(now), "scoring_version": ALGO,
        })
    return out


def mock_sla_alerts(jobs: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    out = []
    for j in jobs:
        if j["sla_status"] == "on_track":
            continue
        late = j["sla_status"] == "late"
        out.append({
            "alert_id": f"AL_{j['job_id']}_SLA", "alert_type": "sla_risk", "severity": "critical" if late else "warning",
            "asset_id": j["asset_id"], "timestamp": _iso(now), "status": "open", "hazard_episode_id": None,
            "distance_to_hazard_m": None, "direction_id": None, "geometry_version": None,
            "context": {"segment_id": None, "geofence_id": None, "job_id": j["job_id"], "delay_estimate_s": j["delay_estimate_s"]},
            "message": (f"{j['job_id']} will miss its window by {j['delay_estimate_s'] / 60:.1f} min" if late
                        else f"{j['job_id']} is at risk: arrival within {SLA_BUFFER_S / 60:.0f} min of the window end"),
            "suggestion": j["suggestion"], "last_evidence_at": _iso(now - timedelta(minutes=2)), "generated_at": _iso(now),
            "expires_at": _iso(now + timedelta(minutes=28)), "freshness": "fresh",
        })
    return out


# --------------------------------------------------------------- MOCK: vehicle health, idle
_HEALTH = {  # static fixtures; TRUCK_001 is the spec's reference scenario (S4 demo trigger)
    "TRUCK_001": dict(engine_temp_c=125, coolant_temp_c=115, oil_temp_c=114.71, brake_temp_front_c=315.32,
                      brake_temp_rear_c=30, transmission_temp_c=127.86, brake_pad_wear_front_pct=25.29,
                      brake_pad_wear_rear_pct=20.23, tyres_psi=[98.18, 93.6, 98.21, 96.63], dtc=["P0217"], odometer_km=185445.7),
    "TRUCK_002": dict(engine_temp_c=92, coolant_temp_c=88, oil_temp_c=101.2, brake_temp_front_c=140.5,
                      brake_temp_rear_c=95.0, transmission_temp_c=96.4, brake_pad_wear_front_pct=11.8,
                      brake_pad_wear_rear_pct=9.4, tyres_psi=[99.1, 98.8, 99.4, 99.0], dtc=[], odometer_km=92310.4),
    "VAN_011": dict(engine_temp_c=88, coolant_temp_c=85, oil_temp_c=96.0, brake_temp_front_c=120.0,
                    brake_temp_rear_c=80.0, transmission_temp_c=88.0, brake_pad_wear_front_pct=33.0,
                    brake_pad_wear_rear_pct=28.5, tyres_psi=[32.1, 31.8, 32.4, 31.9], dtc=[], odometer_km=48120.9),
    "VAN_021": dict(engine_temp_c=90, coolant_temp_c=86, oil_temp_c=98.0, brake_temp_front_c=110.0,
                    brake_temp_rear_c=75.0, transmission_temp_c=90.0, brake_pad_wear_front_pct=18.2,
                    brake_pad_wear_rear_pct=15.0, tyres_psi=[31.0, 31.2, 30.9, 31.1], dtc=[], odometer_km=27455.3),
}
_IDLE = {  # seconds of engine-on standstill; fixtures
    "TRUCK_001": (0, 0), "TRUCK_002": (420, 300), "VAN_011": (0, 0), "VAN_021": (1260, 300),
}
_LABELS = {"engine_temp_c": "Engine", "coolant_temp_c": "Coolant", "oil_temp_c": "Oil",
           "brake_temp_front_c": "Front brake", "transmission_temp_c": "Transmission"}


def _breaches(h: dict) -> list[dict[str, Any]]:
    out = []
    for key, (warn, crit) in THRESHOLDS.items():
        val = h[key]
        if val >= warn:
            out.append({"metric": key, "label": _LABELS[key], "value": val, "unit": "C",
                        "level": "critical" if val >= crit else "warning", "warning_at": warn, "critical_at": crit})
    return out


def mock_health(w: World, now: datetime, asset_id: str) -> dict[str, Any] | None:
    h = _HEALTH.get(asset_id)
    v = next((x for x in w.fleet(now) if x["asset_id"] == asset_id), None)
    if h is None or v is None:
        return None
    breaches = _breaches(h)
    circuit = w.circuit_of(asset_id)
    lens = {sid: w.seg[sid]["length_m"] for sid in circuit}
    share: dict[str, float] = {"good": 0.0, "degraded": 0.0, "poor": 0.0, "unknown": 0.0}
    for sid in circuit:
        share[w.rqi(sid, now)["class"]] += lens[sid] / sum(lens.values())
    driven_km = 38.0  # fixture: distance driven since the health baseline
    km = {c: round(driven_km * s, 1) for c, s in share.items()}
    return {
        "asset_id": asset_id, "asset_class": v["asset_class"], "generated_at": _iso(now), "algo_version": ALGO,
        "engine": {"engine_temp_c": h["engine_temp_c"], "coolant_temp_c": h["coolant_temp_c"], "oil_temp_c": h["oil_temp_c"]},
        "transmission_temp_c": h["transmission_temp_c"],
        "brakes": {"brake_temp_front_c": h["brake_temp_front_c"], "brake_temp_rear_c": h["brake_temp_rear_c"],
                   "brake_pad_wear_front_pct": h["brake_pad_wear_front_pct"], "brake_pad_wear_rear_pct": h["brake_pad_wear_rear_pct"]},
        "tyres_psi": dict(zip(["front_left", "front_right", "rear_left", "rear_right"], h["tyres_psi"])),
        "diagnostic_trouble_codes": h["dtc"], "odometer_km": h["odometer_km"],
        "breaches": breaches,
        "status": "critical" if any(b["level"] == "critical" for b in breaches) else
                  "warning" if breaches or h["dtc"] else "ok",
        "wear": {"unit": "brake_pad_wear_pct_per_km", "per_km_by_road_class": dict(WEAR_PER_KM),
                 "km_by_road_class": km, "km_on_poor_road": km["poor"], "attribution": "mock fixture, not joined from data"},
    }


def mock_maintenance_alerts(w: World, now: datetime) -> list[dict[str, Any]]:
    out = []
    for asset in _HEALTH:
        h = mock_health(w, now, asset)
        if h is None or h["status"] == "ok":
            continue
        parts = [f"{b['label'].lower()} {b['value']:g} C" for b in h["breaches"]]
        if h["diagnostic_trouble_codes"]:
            parts.append("fault code " + ", ".join(h["diagnostic_trouble_codes"]))
        out.append({
            "alert_id": f"AL_{asset}_MAINT", "alert_type": "maintenance", "severity": h["status"], "asset_id": asset,
            "timestamp": _iso(now), "status": "open", "hazard_episode_id": None, "distance_to_hazard_m": None,
            "direction_id": None, "geometry_version": None,
            "context": {"segment_id": None, "geofence_id": None, "job_id": None, "dtc": h["diagnostic_trouble_codes"] or None},
            "message": f"{asset}: " + ", ".join(parts), "suggestion": "Stop safely and arrange inspection."
            if h["status"] == "critical" else "Schedule an inspection.",
            "last_evidence_at": _iso(now - timedelta(seconds=30)), "generated_at": _iso(now),
            "expires_at": _iso(now + timedelta(minutes=10)), "freshness": "fresh",
        })
    return out


def mock_idle(w: World, now: datetime) -> dict[str, Any]:
    rows = []
    for v in w.fleet(now):
        idle_s, expected = _IDLE.get(v["asset_id"], (0, 0))
        excess = max(idle_s - expected, 0)
        rows.append({"asset_id": v["asset_id"], "asset_class": v["asset_class"], "idle_s": idle_s,
                     "expected_idle_s": expected, "excess_idle_s": excess,
                     "fuel_waste_l": round(excess * IDLE_LPH[v["asset_class"]] / 3600, 2),
                     "status": "excess" if excess >= IDLE_MIN_S else "ok"})
    return {"rows": rows, "idle_min_s": IDLE_MIN_S, "fuel_unit": "L",
            "total_fuel_waste_l": round(sum(r["fuel_waste_l"] for r in rows), 2),
            "note": "Fixture idle times; expected idle is time at a planned stop."}


def mock_idle_alerts(w: World, now: datetime) -> list[dict[str, Any]]:
    out = []
    for r in mock_idle(w, now)["rows"]:
        if r["status"] != "excess":
            continue
        out.append({
            "alert_id": f"AL_{r['asset_id']}_IDLE", "alert_type": "idle", "severity": "info", "asset_id": r["asset_id"],
            "timestamp": _iso(now), "status": "open", "hazard_episode_id": None, "distance_to_hazard_m": None,
            "direction_id": None, "geometry_version": None,
            "context": {"segment_id": None, "geofence_id": None, "job_id": None, "excess_idle_s": r["excess_idle_s"]},
            "message": f"{r['asset_id']} idled {r['excess_idle_s'] / 60:.0f} min beyond expected, about {r['fuel_waste_l']:.2f} L of fuel",
            "suggestion": "Switch the engine off when waiting.", "last_evidence_at": _iso(now - timedelta(minutes=1)),
            "generated_at": _iso(now), "expires_at": _iso(now + timedelta(minutes=10)), "freshness": "fresh",
        })
    return out
