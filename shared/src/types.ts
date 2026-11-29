// Types mirror the mock BFF responses, which follow spec 7.6/7.8/7.10.
export type RoadClass = 'good' | 'degraded' | 'poor' | 'unknown'
export type Freshness = 'fresh' | 'stale' | 'unknown'

export interface Meta {
  source: 'mock' | 'kafka' | 'replay'
  run_id: string
  has_data?: boolean
  /** false means that pipeline stage is not deployed (hazards, alerts, routes, jobs, health, idle, truth, pipeline) */
  capabilities?: Record<string, boolean>
  kafka?: {
    connected: boolean
    last_message_age_s: number | null
    applied: Record<string, number>
    dropped: Record<string, number>
  }
  map_version: string
  scenario_now: string
  mode: string
  note: string
}

export interface RqiRecord {
  segment_id: string
  direction_id: string
  rqi: number | null
  class: RoadClass
  confidence: number | null
  freshness: Freshness
  last_evidence_at: string | null
  generated_at: string
  expires_at: string | null
  last_observed_class: RoadClass | null
  last_observed_rqi: number | null
  state_change: string
  algo_version: string
  reason: string
  evidence: {
    n_vehicles: number
    n_passes: number
    speed_drop_ratio: number | null
    baseline_kmh: number | null
    density: number | null
    vibration_confirmed: boolean | null
  }
}

export interface Segment {
  segment_id: string
  direction_id: string
  road_type: string
  length_km: number
  length_m: number
  polyline: [number, number][] // [lat, lon]
  in_city: boolean
  route_only?: boolean
  rqi: RqiRecord
}

export interface Approaching {
  asset_id: string
  distance_to_hazard_m: number
}

export interface Hazard {
  geofence_id: string
  hazard_episode_id: string
  geometry_version: number
  status: 'created' | 'active' | 'stale' | 'cleared' | 'superseded'
  segments: string[]
  direction_id: string
  length_m: number
  confidence: number
  last_evidence_at: string
  expires_at: string
  freshness: Freshness
  polyline: [number, number][]
  approaching: Approaching[]
}

export interface Vehicle {
  asset_id: string
  asset_class: 'heavy' | 'light'
  segment_id: string
  direction_id: string
  along_segment_m: number
  latitude: number
  longitude: number
  heading_deg: number
  speed_kmh: number
  match_quality: number
  status: string
  hazard_distance_m: number | null
  event_time: string
}

export interface Alert {
  alert_id: string
  alert_type: 'hazard_ahead' | 'sla_risk' | 'maintenance' | 'idle'
  severity: 'info' | 'warning' | 'critical'
  asset_id: string
  timestamp: string
  status: 'open' | 'stale' | 'cleared' | 'superseded'
  hazard_episode_id: string | null
  distance_to_hazard_m: number | null
  direction_id: string | null
  context: {
    segment_id: string | null
    geofence_id: string | null
    job_id?: string | null
    delay_estimate_s?: number
    dtc?: string[] | null
    excess_idle_s?: number
  }
  message: string
  suggestion?: string | null
  last_evidence_at: string
  freshness: Freshness
}

export interface Metrics {
  meta: Meta
  vehicles_live: number
  poor_segments: number
  stale_segments: number
  unknown_segments: number
  active_hazards: number | null
  open_alerts: number | null
  deliveries_at_risk?: number | null
  maintenance_alerts?: number | null
  idle_vehicles?: number | null
}

export interface Snapshot {
  seq: number
  meta: Meta
  vehicles: Vehicle[]
  alerts: Alert[]
}

export interface RouteLeg {
  segment_id: string
  length_m: number
  class: RoadClass
  freshness: Freshness
}

export interface DriverMe {
  meta: Meta
  vehicle: Vehicle
  vehicles: string[]
  route: RouteLeg[]
}

// ---- Phase 2 and 3 (mock BFF only until those pipeline stages exist) ----
export type Unavailable = { available: false; reason: string }

export interface RouteLegInfo {
  segment_id: string
  length_m: number
  class: RoadClass
}

export interface RouteOption {
  route_id: string
  distance_km: number
  eta_s: number
  eta_min: number
  projected_arrival: string
  sla_status: 'on_track' | 'at_risk' | 'late' | 'unknown'
  fuel_est_l: number
  wear_est: number
  wear_unit: string
  road_penalty_km: number
  poor_km: number
  unknown_distance_km: number
  min_segment_class: RoadClass
  confidence: number | null
  normalized_cost_components: Record<string, number>
  total_cost: number
  assumptions: string[]
  legs: RouteLegInfo[]
  freshness: Freshness
}

export interface Job {
  job_id: string
  status: 'active' | 'completed'
  asset_id: string
  driver_id: string
  delivery_priority: string
  cargo_sensitivity: string
  current_stop_sequence: number
  total_stops: number
  delivery_window_start: string
  delivery_window_end: string
  planned_route_id: string
  projected_arrival: string
  sla_status: 'on_track' | 'at_risk' | 'late' | 'unknown'
  delay_estimate_s: number
  sla_buffer_s: number
  suggestion: string | null
  recommended_route_id: string
  reason_summary: string
  routes: RouteOption[]
  scoring_version: string
}

export interface Breach {
  metric: string
  label: string
  value: number
  unit: string
  level: 'warning' | 'critical'
  warning_at: number
  critical_at: number
}

export interface Wear {
  unit: string
  per_km_by_road_class: Record<string, number>
  km_by_road_class: Record<string, number>
  km_on_poor_road: number
  attribution: string
}

export interface Health {
  asset_id: string
  asset_class: 'heavy' | 'light'
  engine: { engine_temp_c: number; coolant_temp_c: number; oil_temp_c: number }
  transmission_temp_c: number
  brakes: { brake_temp_front_c: number; brake_temp_rear_c: number; brake_pad_wear_front_pct: number; brake_pad_wear_rear_pct: number }
  tyres_psi: Record<string, number>
  diagnostic_trouble_codes: string[]
  odometer_km: number
  breaches: Breach[]
  status: 'ok' | 'warning' | 'critical'
  wear: Wear
}

export interface MaintenanceVehicle {
  asset_id: string
  status: 'ok' | 'warning' | 'critical'
  breaches: Breach[]
  dtc: string[]
  wear: Wear
  brakes: Health['brakes']
}

export interface IdleRow {
  asset_id: string
  asset_class: string
  idle_s: number
  expected_idle_s: number
  excess_idle_s: number
  fuel_waste_l: number
  status: 'ok' | 'excess'
}

export interface TruthRow {
  segment_id: string
  true_quality: RoadClass
  detected_class: RoadClass
  freshness: Freshness
  agrees: boolean | null
}

export interface PipelineStage {
  name: string
  in: number
  out: number
  dropped: number
}
