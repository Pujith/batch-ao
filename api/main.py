"""Mock BFF for the Batch-AO web dashboard and driver PWA (Phase 1).

Two data sources, chosen by BFF_SOURCE:
  mock  (default)  synthetic fixtures; every response carries `source: "mock"`.
  kafka            processed Condense outputs via api/kafka_source.py (needs KAFKA_* env,
                   see README). Never computes road quality; hazards/alerts are reported
                   unavailable until those stages exist.

Run (from repo root):
    uv run --no-project --python 3.12 --with-requirements api/requirements.txt \
        uvicorn api.main:app --port 8000
    BFF_SOURCE=kafka ... --with-requirements requirements.txt --with-requirements api/requirements.txt
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from api import ops
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
MAP_VERSION = "mock-world-v1"
ALGO_VERSION = "mock-rqi-v0"
LOOKAHEAD_M = 1500.0  # PROPOSED, mock only
CYCLE_START = time.time()

SOURCE = os.environ.get("BFF_SOURCE", "mock").lower()  # "mock" (fixtures) or "kafka" (processed outputs)
if SOURCE not in ("mock", "kafka"):
    raise SystemExit("BFF_SOURCE must be 'mock' or 'kafka'")
STORE: Any = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Kafka mode: start the background consumer. Missing settings fail fast with names only."""
    global STORE
    reader = None
    if SOURCE == "kafka":
        from api.kafka_source import KafkaReader, Store  # lazy: mock mode needs no Kafka libraries

        STORE = Store()
        replay = os.environ.get("BFF_REPLAY_FILE")
        if replay:  # offline check of the API/UI against captured processed events; no broker involved
            STORE.source, STORE.connected = "replay", True
            with open(replay) as fh:
                for line in fh:
                    if line.strip():
                        STORE.apply(json.loads(line))
        else:
            reader = KafkaReader(STORE)
            reader.start()
    yield
    if reader:
        reader.stop()


app = FastAPI(title="Batch-AO BFF", version="0.2.0", lifespan=lifespan)

# Hosted frontends call this API cross-origin. BFF_CORS_ORIGINS can override the default for previews
# or additional apps; values are comma-separated exact origins, with no wildcard.
_cors_origins = os.environ.get("BFF_CORS_ORIGINS") or "https://batch-ao-7khc.vercel.app"
_origins = [o.strip().rstrip("/") for o in _cors_origins.split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET"], allow_headers=["*"])


# --------------------------------------------------------------------------- world
def _load_reference() -> list[dict[str, Any]]:
    raw = json.loads((ROOT / "config" / "reference-segments.dev.json").read_text())
    return [
        {
            "segment_id": r["segment_id"],
            "direction_id": r["direction_id"],
            "road_type": r["payload"]["road_type"],
            "length_km": r["payload"]["length_km"],
            "polyline": r["payload"]["polyline"],  # [lat, lon]
            "geometry_version": r["payload"]["geometry_version"],
            "next": r["payload"]["next_segments"],
            "in_city": False,
        }
        for r in raw
    ]


def _city_segments() -> list[dict[str, Any]]:
    """Mock-only city loop south of the highway so the map has more than one road."""
    pts = [
        ("CITY_A", [[12.9640, 77.5900], [12.9640, 77.5990]], "arterial", "CITY_B"),
        ("CITY_B", [[12.9640, 77.5990], [12.9585, 77.5990]], "city", "CITY_C"),
        ("CITY_C", [[12.9585, 77.5990], [12.9585, 77.5900]], "city", "CITY_D"),
        ("CITY_D", [[12.9585, 77.5900], [12.9640, 77.5900]], "city", "CITY_A"),
    ]
    out = []
    for sid, poly, rt, nxt in pts:
        length = _polyline_m(poly) / 1000
        out.append(
            {
                "segment_id": sid,
                "direction_id": "loop",
                "road_type": rt,
                "length_km": round(length, 3),
                "polyline": poly,
                "geometry_version": MAP_VERSION,
                "next": [{"segment_id": nxt, "direction_id": "loop"}],
                "in_city": True,
            }
        )
    return out


def _hav_m(a: list[float], b: list[float]) -> float:
    r = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _polyline_m(poly: list[list[float]]) -> float:
    return sum(_hav_m(poly[i], poly[i + 1]) for i in range(len(poly) - 1))


def _point_at(poly: list[list[float]], dist_m: float) -> tuple[list[float], float]:
    walked = 0.0
    for i in range(len(poly) - 1):
        leg = _hav_m(poly[i], poly[i + 1])
        if walked + leg >= dist_m or i == len(poly) - 2:
            f = 0 if leg == 0 else min(max((dist_m - walked) / leg, 0), 1)
            lat = poly[i][0] + (poly[i + 1][0] - poly[i][0]) * f
            lon = poly[i][1] + (poly[i + 1][1] - poly[i][1]) * f
            hdg = (math.degrees(math.atan2(poly[i + 1][1] - poly[i][1], poly[i + 1][0] - poly[i][0])) + 360) % 360
            return [lat, lon], hdg
        walked += leg
    return poly[-1], 90.0


def _detour_segments() -> list[dict[str, Any]]:
    """Mock-only alternative to the poor HW_SLOW stretch: south, east, north (about 2.9 km, longer but good)."""
    a_end = _load_reference()[0]["polyline"][-1]  # end of HW_APPROACH
    r_start = _load_reference()[2]["polyline"][0]  # start of HW_RECOVERY
    south = 12.9660
    legs = [
        ("DETOUR_1", [a_end, [south, a_end[1]]], "DETOUR_2"),
        ("DETOUR_2", [[south, a_end[1]], [south, r_start[1]]], "DETOUR_3"),
        ("DETOUR_3", [[south, r_start[1]], r_start], "HW_RECOVERY"),
    ]
    return [{"segment_id": sid, "direction_id": "east", "road_type": "highway",
             "length_km": round(_polyline_m(poly) / 1000, 3), "polyline": poly, "geometry_version": MAP_VERSION,
             "next": [{"segment_id": nxt, "direction_id": "east"}], "in_city": False} for sid, poly, nxt in legs]


SEGMENTS = _load_reference() + _city_segments() + _detour_segments()
SEG = {s["segment_id"]: s for s in SEGMENTS}
for s in SEGMENTS:
    s["length_m"] = _polyline_m(s["polyline"])

HIGHWAY = ["HW_APPROACH", "HW_SLOW", "HW_RECOVERY"]
CITY = ["CITY_A", "CITY_B", "CITY_C", "CITY_D"]

# Vehicles: (asset_id, class, circuit, start offset in metres, free-flow km/h)
FLEET = [
    ("TRUCK_001", "heavy", HIGHWAY, 0.0, 88.0),
    ("TRUCK_002", "heavy", HIGHWAY, 1700.0, 84.0),
    ("VAN_011", "light", HIGHWAY, 3100.0, 92.0),
    ("VAN_021", "light", CITY, 0.0, 55.0),
]


# ------------------------------------------------------------------- RQI fixtures
def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def rqi_record(seg_id: str, now: datetime) -> dict[str, Any]:
    """Illustrative RQI records following spec 7.8. One poor, one good, one stale, rest unknown."""
    base = {
        "segment_id": seg_id,
        "direction_id": SEG[seg_id]["direction_id"],
        "algo_version": ALGO_VERSION,
        "generated_at": _iso(now),
        "timestamp": _iso(now),
    }
    if seg_id == "HW_SLOW":
        seen = now - timedelta(minutes=2)
        return {**base, "rqi": 31.0, "class": "poor", "confidence": 0.78, "freshness": "fresh",
                "last_evidence_at": _iso(seen), "expires_at": _iso(seen + timedelta(minutes=30)),
                "last_observed_class": "poor", "last_observed_rqi": 31.0, "state_change": "to_poor",
                "evidence": {"n_vehicles": 3, "n_passes": 5, "speed_drop_ratio": 0.29, "baseline_kmh": 88.0,
                             "density": 3.0, "vibration_confirmed": None},
                "reason": "Moving speed fell to 29% of the vehicles' own earlier highway speed at low traffic density."}
    if seg_id == "HW_APPROACH":
        seen = now - timedelta(minutes=4)
        return {**base, "rqi": 88.0, "class": "good", "confidence": 0.7, "freshness": "fresh",
                "last_evidence_at": _iso(seen), "expires_at": _iso(seen + timedelta(minutes=30)),
                "last_observed_class": "good", "last_observed_rqi": 88.0, "state_change": "none",
                "evidence": {"n_vehicles": 3, "n_passes": 6, "speed_drop_ratio": 0.98, "baseline_kmh": 90.0,
                             "density": 2.0, "vibration_confirmed": None},
                "reason": "Passes held the journey reference speed."}
    if seg_id == "HW_RECOVERY":
        seen = now - timedelta(minutes=3)
        return {**base, "rqi": 72.0, "class": "degraded", "confidence": 0.52, "freshness": "fresh",
                "last_evidence_at": _iso(seen), "expires_at": _iso(seen + timedelta(minutes=30)),
                "last_observed_class": "degraded", "last_observed_rqi": 72.0, "state_change": "to_degraded",
                "evidence": {"n_vehicles": 2, "n_passes": 3, "speed_drop_ratio": 0.8, "baseline_kmh": 90.0,
                             "density": 2.0, "vibration_confirmed": None},
                "reason": "Partial speed recovery; evidence from two vehicles only."}
    if seg_id.startswith("DETOUR_"):
        seen = now - timedelta(minutes=5)
        return {**base, "rqi": 90.0, "class": "good", "confidence": 0.6, "freshness": "fresh",
                "last_evidence_at": _iso(seen), "expires_at": _iso(seen + timedelta(minutes=30)),
                "last_observed_class": "good", "last_observed_rqi": 90.0, "state_change": "none",
                "evidence": {"n_vehicles": 2, "n_passes": 2, "speed_drop_ratio": 0.99, "baseline_kmh": 88.0,
                             "density": 1.0, "vibration_confirmed": None},
                "reason": "Mock fixture: detour held the journey reference speed."}
    if seg_id == "CITY_B":
        seen = now - timedelta(hours=3)
        return {**base, "rqi": None, "class": "unknown", "confidence": 0.0, "freshness": "stale",
                "last_evidence_at": _iso(seen), "expires_at": _iso(seen + timedelta(minutes=30)),
                "last_observed_class": "poor", "last_observed_rqi": 38.0, "state_change": "to_unknown",
                "evidence": {"n_vehicles": 0, "n_passes": 0, "speed_drop_ratio": None, "baseline_kmh": None,
                             "density": None, "vibration_confirmed": None},
                "reason": "Evidence expired. Last observed poor; not treated as repaired."}
    return {**base, "rqi": None, "class": "unknown", "confidence": 0.0, "freshness": "unknown",
            "last_evidence_at": None, "expires_at": None, "last_observed_class": None,
            "last_observed_rqi": None, "state_change": "none",
            "evidence": {"n_vehicles": 0, "n_passes": 0, "speed_drop_ratio": None, "baseline_kmh": None,
                         "density": None, "vibration_confirmed": None},
            "reason": "No supported evidence yet."}


def hazards(now: datetime) -> list[dict[str, Any]]:
    seen = now - timedelta(minutes=2)
    return [
        {"geofence_id": "GF_HW_SLOW", "hazard_episode_id": "EP_0001", "geometry_version": 1,
         "status": "active", "segments": ["HW_SLOW"], "direction_id": "east", "length_m": SEG["HW_SLOW"]["length_m"],
         "confidence": 0.78, "last_evidence_at": _iso(seen), "expires_at": _iso(seen + timedelta(minutes=30)),
         "freshness": "fresh", "polyline": SEG["HW_SLOW"]["polyline"]},
        {"geofence_id": "GF_CITY_B", "hazard_episode_id": "EP_0000", "geometry_version": 1,
         "status": "stale", "segments": ["CITY_B"], "direction_id": "loop", "length_m": SEG["CITY_B"]["length_m"],
         "confidence": 0.0, "last_evidence_at": _iso(now - timedelta(hours=3)),
         "expires_at": _iso(now - timedelta(hours=2, minutes=30)), "freshness": "stale",
         "polyline": SEG["CITY_B"]["polyline"]},
    ]


# --------------------------------------------------------------------- vehicles
def _circuit_len(circuit: list[str]) -> float:
    return sum(SEG[s]["length_m"] for s in circuit)


def vehicle_state(spec: tuple, t: float) -> dict[str, Any]:
    asset, cls, circuit, offset, freeflow = spec
    total = _circuit_len(circuit)
    # Distance is integrated at a steady average so position is a pure function of time.
    slow_scale = 0.30 if "HW_SLOW" in circuit else 1.0
    avg = freeflow * 0.78  # km/h average over circuit, mock
    pos = (offset + (t * 8.0 * (avg / 70.0))) % total  # 8x accelerated demo clock
    walked, idx = 0.0, 0
    for i, sid in enumerate(circuit):
        if walked + SEG[sid]["length_m"] > pos:
            idx = i
            break
        walked += SEG[sid]["length_m"]
    sid = circuit[idx]
    along = pos - walked
    latlon, hdg = _point_at(SEG[sid]["polyline"], along)
    speed = freeflow * (slow_scale if sid == "HW_SLOW" else 1.0)
    return {
        "asset_id": asset, "asset_class": cls, "segment_id": sid, "direction_id": SEG[sid]["direction_id"],
        "along_segment_m": round(along, 1), "latitude": latlon[0], "longitude": latlon[1],
        "heading_deg": round(hdg, 1), "speed_kmh": round(speed, 1), "match_quality": 0.9,
        "status": "moving", "_circuit": circuit, "_idx": idx, "_pos": pos,
    }


def distance_to_segment_m(v: dict[str, Any], target: str) -> float | None:
    """Route distance ahead along the vehicle's directed circuit, or None if not on route."""
    circuit = v["_circuit"]
    if target not in circuit:
        return None
    walked = 0.0
    start = v["_idx"]
    for k in range(len(circuit)):
        sid = circuit[(start + k) % len(circuit)]
        if k == 0:
            if sid == target:
                return 0.0
            walked += SEG[sid]["length_m"] - v["along_segment_m"]
        else:
            if sid == target:
                return walked
            walked += SEG[sid]["length_m"]
    return None


def fleet(now: datetime) -> list[dict[str, Any]]:
    t = time.time() - CYCLE_START
    out = []
    for spec in FLEET:
        v = vehicle_state(spec, t)
        d = distance_to_segment_m(v, "HW_SLOW")
        v["hazard_distance_m"] = None if d is None else round(d)
        v["event_time"] = _iso(now)
        out.append({k: val for k, val in v.items() if not k.startswith("_")})
    return out


def hazard_alerts(now: datetime) -> list[dict[str, Any]]:
    out = []
    for v in fleet(now):
        d = v["hazard_distance_m"]
        if d is not None and 0 < d <= LOOKAHEAD_M and v["segment_id"] != "HW_SLOW":
            out.append({
                "alert_id": f"AL_{v['asset_id']}_EP_0001", "alert_type": "hazard_ahead", "severity": "warning",
                "asset_id": v["asset_id"], "timestamp": _iso(now), "status": "open",
                "hazard_episode_id": "EP_0001", "geometry_version": 1, "direction_id": "east",
                "distance_to_hazard_m": d, "context": {"segment_id": "HW_SLOW", "geofence_id": "GF_HW_SLOW"},
                "message": f"Poor road ahead on HW_SLOW in {d} m",
                "last_evidence_at": _iso(now - timedelta(minutes=2)), "generated_at": _iso(now),
                "expires_at": _iso(now + timedelta(minutes=28)), "freshness": "fresh",
            })
    return out


def _circuit_of(asset_id: str) -> list[str]:
    return next(spec[2] for spec in FLEET if spec[0] == asset_id)


WORLD = ops.World(SEG, rqi_record, fleet, _circuit_of)


def alerts(now: datetime) -> list[dict[str, Any]]:
    """Unified mock feed: hazard, SLA, maintenance and idle alerts, most severe first."""
    out = (hazard_alerts(now) + ops.mock_sla_alerts(ops.mock_jobs(WORLD, now), now)
           + ops.mock_maintenance_alerts(WORLD, now) + ops.mock_idle_alerts(WORLD, now))
    rank = {"critical": 0, "warning": 1, "info": 2}
    return sorted(out, key=lambda a: rank[a["severity"]])


def seg_response(now: datetime) -> list[dict[str, Any]]:
    return [{**{k: v for k, v in s.items() if k != "next"}, "rqi": rqi_record(s["segment_id"], now)}
            for s in SEGMENTS]


# -------------------------------------------------------------------------- API
TRUTH = ops.load_truth()
CAPS = {"hazards": True, "alerts": True, "routes": True, "jobs": True, "health": True, "idle": True,
        "truth": bool(TRUTH), "pipeline": True}


def meta(now: datetime) -> dict[str, Any]:
    return {"source": "mock", "run_id": "mock-run-001", "map_version": MAP_VERSION,
            "scenario_now": _iso(now), "mode": "accelerated", "note": "Synthetic fixture data, not pipeline output.",
            "has_data": True, "capabilities": CAPS}


# Demo mode: a request with ?demo=1 is answered from the built-in synthetic fixtures even when the API reads Kafka,
# so first-time visitors see every feature populated and moving. The flag is per request; nothing is written or stored.
_DEMO: ContextVar[bool] = ContextVar("demo", default=False)


def _live() -> bool:
    return SOURCE == "kafka" and not _DEMO.get()


@app.middleware("http")
async def demo_switch(request: Request, call_next):
    token = _DEMO.set(request.query_params.get("demo") == "1")
    try:
        return await call_next(request)
    finally:
        _DEMO.reset(token)


def _meta() -> dict[str, Any]:
    return STORE.meta() if _live() else meta(_now())


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {"status": "ok", "source": SOURCE, **({"kafka_connected": STORE.connected} if STORE else {})}


@app.get("/api/meta")
def get_meta() -> dict[str, Any]:
    return _meta()


@app.get("/api/runs")
def runs() -> list[dict[str, Any]]:
    return [_meta()]


@app.get("/api/segments")
def segments() -> dict[str, Any]:
    if _live():
        return {"meta": STORE.meta(), "segments": STORE.segments()}
    now = _now()
    return {"meta": meta(now), "segments": seg_response(now)}


@app.get("/api/segments/{segment_id}")
def segment(segment_id: str) -> dict[str, Any]:
    if _live():
        found = STORE.segment(segment_id)
    else:
        found = next((s for s in seg_response(_now()) if s["segment_id"] == segment_id), None)
    if found is None:
        raise HTTPException(404, "unknown segment")
    return found


@app.get("/api/hazards")
def get_hazards() -> dict[str, Any]:
    if _live():
        return {"meta": STORE.meta(), "hazards": []}  # hazard stage not deployed
    now = _now()
    f = fleet(now)
    hz = hazards(now)
    for h in hz:
        h["approaching"] = [
            {"asset_id": v["asset_id"], "distance_to_hazard_m": v["hazard_distance_m"]}
            for v in f
            if h["geofence_id"] == "GF_HW_SLOW" and v["hazard_distance_m"] is not None
            and 0 < v["hazard_distance_m"] <= LOOKAHEAD_M and v["segment_id"] != "HW_SLOW"
        ]
    return {"meta": meta(now), "hazards": hz}


@app.get("/api/vehicles")
def vehicles() -> dict[str, Any]:
    if _live():
        return {"meta": STORE.meta(), "vehicles": STORE.vehicles()}
    now = _now()
    return {"meta": meta(now), "vehicles": fleet(now)}


@app.get("/api/alerts")
def get_alerts() -> dict[str, Any]:
    if _live():
        return {"meta": STORE.meta(), "alerts": STORE.alerts()}  # delivery alerts only; no hazard stage yet
    now = _now()
    return {"meta": meta(now), "alerts": alerts(now)}


@app.get("/api/metrics")
def metrics() -> dict[str, Any]:
    if _live():
        return STORE.metrics()
    now = _now()
    recs = [rqi_record(s["segment_id"], now) for s in SEGMENTS]
    return {
        "meta": meta(now),
        "vehicles_live": len(FLEET),
        "poor_segments": sum(1 for r in recs if r["class"] == "poor" and r["freshness"] == "fresh"),
        "stale_segments": sum(1 for r in recs if r["freshness"] == "stale"),
        "unknown_segments": sum(1 for r in recs if r["class"] == "unknown"),
        "active_hazards": sum(1 for h in hazards(now) if h["status"] == "active"),
        "open_alerts": len(alerts(now)),
        "deliveries_at_risk": sum(1 for j in ops.mock_jobs(WORLD, now) if j["sla_status"] != "on_track"),
        "maintenance_alerts": len(ops.mock_maintenance_alerts(WORLD, now)),
        "idle_vehicles": sum(1 for r in ops.mock_idle(WORLD, now)["rows"] if r["status"] == "excess"),
    }


# Driver (no auth; vehicle chosen by query for the demo)
@app.get("/api/driver/me")
def driver_me(vehicle: str = Query("TRUCK_001")) -> dict[str, Any]:
    if _live():
        found = STORE.driver_me(vehicle)
        if found is None:
            raise HTTPException(404, "vehicle not live")
        return found
    now = _now()
    v = next((x for x in fleet(now) if x["asset_id"] == vehicle), None)
    if v is None:
        raise HTTPException(404, "unknown vehicle")
    spec = next(s for s in FLEET if s[0] == vehicle)
    circuit = spec[2]
    start = circuit.index(v["segment_id"])
    ordered = [circuit[(start + k) % len(circuit)] for k in range(len(circuit))]
    route = [{"segment_id": sid, "length_m": round(SEG[sid]["length_m"]),
              "class": rqi_record(sid, now)["class"], "freshness": rqi_record(sid, now)["freshness"]}
             for sid in ordered]
    return {"meta": meta(now), "vehicle": v, "vehicles": [x["asset_id"] for x in fleet(now)], "route": route}


@app.get("/api/driver/alerts")
def driver_alerts(vehicle: str = Query("TRUCK_001")) -> dict[str, Any]:
    if _live():
        return {"meta": STORE.meta(), "alerts": [a for a in STORE.alerts() if a["asset_id"] == vehicle]}
    now = _now()
    return {"meta": meta(now), "alerts": [a for a in alerts(now) if a["asset_id"] == vehicle]}


@app.get("/api/stream")
async def stream(vehicle: str | None = None) -> StreamingResponse:
    live = _live()  # fixed for the life of this connection

    async def gen():
        seq = 0
        while True:
            seq += 1
            if live:
                mine = [a for a in STORE.alerts() if vehicle is None or a["asset_id"] == vehicle]
                payload = {"seq": seq, "meta": STORE.meta(), "vehicles": STORE.vehicles(), "alerts": mine}
            else:
                now = _now()
                payload = {"seq": seq, "meta": meta(now), "vehicles": fleet(now), "alerts": alerts(now)}
                if vehicle:
                    payload["alerts"] = [a for a in payload["alerts"] if a["asset_id"] == vehicle]
            yield f"id: {seq}\nevent: snapshot\ndata: {json.dumps(payload)}\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ------------------------------------------------------------------ Phase 2 and 3 views
# Kafka mode: these stages do not exist in the pipeline yet, so the API says so instead of inventing data.
def _unavailable(stage: str, **empty: Any) -> dict[str, Any]:
    return {"meta": _meta(), "available": False, "reason": f"The {stage} stage is not deployed in the pipeline yet.", **empty}


def _job(job_id: str) -> tuple[datetime, dict[str, Any]]:
    now = _now()
    job = next((j for j in ops.mock_jobs(WORLD, now) if j["job_id"] == job_id), None)
    if job is None:
        raise HTTPException(404, "unknown or inactive job")
    return now, job


@app.get("/api/jobs")
def get_jobs() -> dict[str, Any]:
    if _live():
        if not STORE.decisions_enabled():
            return _unavailable("route cost and delivery SLA", jobs=[])
        return {"meta": STORE.meta(), "available": True, "jobs": STORE.jobs_view()}
    now = _now()
    return {"meta": meta(now), "available": True, "jobs": ops.mock_jobs(WORLD, now)}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    if _live():
        found = STORE.job(job_id) if STORE.decisions_enabled() else None
        if found is None:
            raise HTTPException(404, "unknown job, or the route and SLA stage is not deployed")
        return {"meta": STORE.meta(), "available": True, "job": found}
    now, job = _job(job_id)
    return {"meta": meta(now), "available": True, "job": job}


@app.get("/api/jobs/{job_id}/routes")
def get_job_routes(job_id: str) -> dict[str, Any]:
    if _live():
        found = STORE.job(job_id) if STORE.decisions_enabled() else None
        if found is None:
            raise HTTPException(404, "unknown job, or the route and SLA stage is not deployed")
        return {"meta": STORE.meta(), "available": True, "job_id": job_id, "recommended_route_id": found["recommended_route_id"],
                "reason_summary": found["reason_summary"], "scoring_version": found["scoring_version"], "routes": found["routes"]}
    now, job = _job(job_id)
    return {"meta": meta(now), "available": True, "job_id": job_id, "recommended_route_id": job["recommended_route_id"],
            "reason_summary": job["reason_summary"], "scoring_version": job["scoring_version"], "routes": job["routes"]}


@app.get("/api/vehicles/{asset_id}/health")
def get_health(asset_id: str) -> dict[str, Any]:
    if _live():
        raise HTTPException(404, "health stage not deployed")
    now = _now()
    h = ops.mock_health(WORLD, now, asset_id)
    if h is None:
        raise HTTPException(404, "unknown vehicle")
    return {"meta": meta(now), "available": True, "health": h}


@app.get("/api/vehicles/{asset_id}/wear")
def get_wear(asset_id: str) -> dict[str, Any]:
    if _live():
        raise HTTPException(404, "health stage not deployed")
    now = _now()
    h = ops.mock_health(WORLD, now, asset_id)
    if h is None:
        raise HTTPException(404, "unknown vehicle")
    return {"meta": meta(now), "available": True, "asset_id": asset_id, "wear": h["wear"]}


@app.get("/api/maintenance")
def get_maintenance() -> dict[str, Any]:
    if _live():
        return _unavailable("vehicle health", alerts=[], vehicles=[])
    now = _now()
    hs = [ops.mock_health(WORLD, now, a) for a in ops._HEALTH]
    return {"meta": meta(now), "available": True, "alerts": ops.mock_maintenance_alerts(WORLD, now),
            "vehicles": [{"asset_id": h["asset_id"], "status": h["status"], "breaches": h["breaches"],
                          "dtc": h["diagnostic_trouble_codes"], "wear": h["wear"], "brakes": h["brakes"]}
                         for h in hs if h]}


@app.get("/api/idle")
def get_idle() -> dict[str, Any]:
    if _live():
        return _unavailable("idle and fuel waste", rows=[])
    now = _now()
    return {"meta": meta(now), "available": True, **ops.mock_idle(WORLD, now)}


@app.get("/api/ground-truth")
def get_truth() -> dict[str, Any]:
    if not TRUTH:
        return _unavailable("simulator truth", rows=[])
    segs = STORE.segments() if _live() else seg_response(_now())
    return {"meta": _meta(), "available": True, **ops.truth_panel(segs, TRUTH)}


@app.get("/api/pipeline-health")
def get_pipeline_health() -> dict[str, Any]:
    if _live():
        k = STORE.meta()["kafka"]
        return {"meta": STORE.meta(), "available": True, "bff": k, "stages": [],
                "note": "Per-stage counts live in the Condense logs; the BFF only sees what it consumes."}
    t = int(time.time() - CYCLE_START)
    stages = [{"name": n, "in": t * a, "out": t * a - d, "dropped": d} for n, a, d in
              (("normalize", 6, 0), ("match", 6, 4), ("passes", 1, 0), ("rqi", 1, 0))]
    return {"meta": meta(_now()), "available": True, "stages": stages,
            "bff": {"connected": True, "last_message_age_s": 0.0, "applied": {}, "dropped": {}},
            "note": "Mock counters, not pipeline output."}


# Driver views
@app.get("/api/driver/job")
def driver_job(vehicle: str = Query("TRUCK_001")) -> dict[str, Any]:
    if _live():
        if not STORE.decisions_enabled():
            return _unavailable("route cost and delivery SLA", job=None)
        return {"meta": STORE.meta(), "available": True, "job": STORE.driver_job(vehicle)}
    now = _now()
    job = next((j for j in ops.mock_jobs(WORLD, now) if j["asset_id"] == vehicle), None)
    return {"meta": meta(now), "available": True, "job": job}


@app.get("/api/driver/vehicle")
def driver_vehicle(vehicle: str = Query("TRUCK_001")) -> dict[str, Any]:
    if _live():
        return _unavailable("vehicle health and idle", health=None, idle=None, alerts=[])
    now = _now()
    h = ops.mock_health(WORLD, now, vehicle)
    if h is None:
        raise HTTPException(404, "unknown vehicle")
    idle = next((r for r in ops.mock_idle(WORLD, now)["rows"] if r["asset_id"] == vehicle), None)
    mine = [a for a in alerts(now) if a["asset_id"] == vehicle and a["alert_type"] in ("maintenance", "idle")]
    return {"meta": meta(now), "available": True, "health": h, "idle": idle, "alerts": mine}
# Keep the API usable on Python-only hosts without a frontend build.
web_dist = ROOT / "web" / "dist"
if web_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="web")
else:
    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def backend_root() -> dict[str, str]:
        return {"service": "Road-QI API", "health": "/healthz", "docs": "/docs"}
