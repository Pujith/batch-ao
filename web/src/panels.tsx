import type { ReactNode } from 'react'
import { api } from '@shared/api'
import { CLASS_LABEL, fmtMetres, fmtTime } from '@shared/format'
import { humanize, idTitle, jobName, routeName, segmentName, vehicleName } from '@shared/names'
import type { Health, IdleRow, Job, MaintenanceVehicle, RouteOption } from '@shared/types'
import { useRest, type Load } from './useFleetData'

type Opt = { available: boolean; reason?: string }

/** Loads a panel's data only while its tab is open; handles loading, error and "stage not deployed". */
function Gate<T extends Opt>({ load, children }: { load: Load<T>; children: (d: T) => ReactNode }) {
  if (load.status === 'loading') return <div className="skeleton" aria-busy="true"><span /><span /><span /></div>
  if (load.status === 'error')
    return <p className="state state-error" role="alert">Could not load data from the API ({load.message}). It retries every few seconds.</p>
  if (!load.data.available)
    return <p className="state">{load.data.reason ?? 'This view is not available yet.'} The pipeline does not publish it, so nothing is shown rather than made-up values.</p>
  return <>{children(load.data)}</>
}

const SLA_LABEL = { on_track: 'On track', at_risk: 'At risk', late: 'Late', unknown: 'Unknown' } as const
const Sla = ({ s }: { s: keyof typeof SLA_LABEL }) => <span className={`chip chip-${s}`}>{SLA_LABEL[s]}</span>
/** Finished jobs show their outcome instead of a forecast. */
const JobSla = ({ j }: { j: Job }) =>
  j.status === 'completed'
    ? <span className={`chip chip-${j.sla_status}`}>{j.sla_status === 'late' ? 'Delivered late' : 'Delivered on time'}</span>
    : <Sla s={j.sla_status} />
const Status = ({ s }: { s: 'ok' | 'warning' | 'critical' }) => <span className={`chip chip-${s}`}>{s === 'ok' ? 'OK' : s}</span>

// ------------------------------------------------------------------------------- routes
function RouteTable({ job, route, onRoute }: { job: Job; route: string | null; onRoute: (id: string) => void }) {
  const best = job.recommended_route_id
  const shown = job.routes.find((r) => r.route_id === route) ?? job.routes.find((r) => r.route_id === best) ?? job.routes[0]
  return (
    <>
      <p className="why">{humanize(job.reason_summary)}</p>
      <table className="table">
        <thead>
          <tr><th>Route</th><th className="r">ETA</th><th className="r">Distance</th><th className="r">Fuel</th><th className="r">Poor road</th><th>On time?</th></tr>
        </thead>
        <tbody>
          {job.routes.map((r) => (
            <tr key={r.route_id} className={shown?.route_id === r.route_id ? 'sel' : undefined}>
              <td>
                <button className="link" onClick={() => onRoute(r.route_id)} aria-pressed={shown?.route_id === r.route_id} title={idTitle(r.route_id)}>{routeName(r.route_id)}</button>
                <span className="sub">{r.route_id === best ? 'Recommended' : r.route_id === job.planned_route_id ? 'Planned' : 'Alternative'}</span>
              </td>
              <td className="r num">{r.eta_min.toFixed(1)} min</td>
              <td className="r num">{r.distance_km.toFixed(1)} km</td>
              <td className="r num">{r.fuel_est_l.toFixed(1)} L</td>
              <td className="r num">{r.poor_km.toFixed(1)} km</td>
              <td><Sla s={r.sla_status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      {shown && <RouteDetail r={shown} recommended={shown.route_id === best} />}
    </>
  )
}

const COST_PART: Record<string, string> = { eta: 'travel time', fuel: 'fuel', wear: 'wear', road_quality: 'road quality', sla: 'deadline' }

function RouteDetail({ r, recommended }: { r: RouteOption; recommended: boolean }) {
  const rows: [string, string][] = [
    ['Brake wear', `${r.wear_est.toFixed(3)} (${r.wear_unit.replace(/_pct$/, ' %').replace(/_/g, ' ')})`],
    ['Bad-road penalty', `${r.road_penalty_km.toFixed(2)} km, weighted by road quality`],
    ['Road not yet rated', `${r.unknown_distance_km.toFixed(1)} km`],
    ['Worst road on route', CLASS_LABEL[r.min_segment_class]],
    ['Confidence', r.confidence === null ? 'no data' : `${Math.round(r.confidence * 100)} % (weakest section, an estimate)`],
    ['Total cost', `${r.total_cost.toFixed(3)} (lower is better)`],
  ]
  return (
    <section className="entry" aria-label={routeName(r.route_id)}>
      <header className="entry-head"><h3 title={idTitle(r.route_id)}>{routeName(r.route_id)}{recommended ? ' (recommended)' : ''}</h3></header>
      <ul className="legs">
        {r.legs.map((l) => (
          <li key={l.segment_id}><span className={`key key-${l.class}`} aria-hidden="true" /><span title={idTitle(l.segment_id)}>{segmentName(l.segment_id)}</span><span className="sub">{CLASS_LABEL[l.class]}</span><span className="num r">{fmtMetres(l.length_m)}</span></li>
        ))}
      </ul>
      <dl className="grid">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className="num">{v}</dd></div>)}</dl>
      <p className="sub">Cost made up of: {Object.entries(r.normalized_cost_components).map(([k, v]) => `${COST_PART[k] ?? k.replace('_', ' ')} ${v.toFixed(3)}`).join(', ')}.</p>
      <p className="sub">Assumptions: {humanize(r.assumptions.join('; '))}.</p>
    </section>
  )
}

export function RoutesPanel({ active, job, route, onSelect }: {
  active: boolean; job: string | null; route: string | null; onSelect: (job: string | null, route: string | null) => void
}) {
  const load = useRest(api.jobs, 5000, active)
  return (
    <Gate load={load}>
      {(d) => {
        if (d.jobs.length === 0) return <p className="state"><strong>No deliveries right now.</strong> Active deliveries and their route options appear here.</p>
        const cur = d.jobs.find((j) => j.job_id === job) ?? d.jobs[0]
        return (
          <>
            <div className="seg" role="group" aria-label="Delivery job">
              {d.jobs.map((j) => (
                <button key={j.job_id} className="seg-btn" aria-pressed={cur.job_id === j.job_id} onClick={() => onSelect(j.job_id, null)} title={idTitle(j.job_id)}>{jobName(j.job_id)}</button>
              ))}
            </div>
            <p className="sub">{vehicleName(cur.asset_id)}, stop {cur.current_stop_sequence} of {cur.total_stops}, window ends {fmtTime(cur.delivery_window_end)}.</p>
            {cur.status === 'completed' || cur.routes.length === 0
              ? <p className="state">{humanize(cur.reason_summary)}</p>
              : <RouteTable job={cur} route={route} onRoute={(r) => onSelect(cur.job_id, r)} />}
          </>
        )
      }}
    </Gate>
  )
}

/** Segment ids of the route being looked at, for the map highlight. */
export function highlightFor(jobs: Job[] | null, job: string | null, route: string | null): string[] {
  const j = jobs?.find((x) => x.job_id === job) ?? jobs?.[0]
  const r = j?.routes.find((x) => x.route_id === (route ?? j.recommended_route_id)) ?? j?.routes[0]
  return r ? r.legs.map((l) => l.segment_id) : []
}

export function useJobsForMap(active: boolean) {
  const load = useRest(api.jobs, 5000, active)
  return load.status === 'ready' && load.data.available ? load.data.jobs : null
}

// ---------------------------------------------------------------------------- deliveries
export function DeliveriesPanel({ onOpen }: { onOpen: (job: string) => void }) {
  const load = useRest(api.jobs, 5000)
  return (
    <Gate load={load}>
      {(d) => d.jobs.length === 0 ? <p className="state"><strong>No deliveries right now.</strong> Active deliveries appear here with their status.</p> : (
        <ul className="list">
          {[...d.jobs].sort((a, b) => ['late', 'at_risk', 'on_track', 'unknown'].indexOf(a.sla_status) - ['late', 'at_risk', 'on_track', 'unknown'].indexOf(b.sla_status)).map((j) => (
            <li key={j.job_id}>
              <div className="row-head"><button className="link" onClick={() => onOpen(j.job_id)} title={idTitle(j.job_id)}>{jobName(j.job_id)} · {vehicleName(j.asset_id)}</button><JobSla j={j} /></div>
              <p className="sub">Stop {j.current_stop_sequence} of {j.total_stops}, {j.delivery_priority} priority, {j.cargo_sensitivity} cargo.</p>
              <p className="sub num">Window ends {fmtTime(j.delivery_window_end)}, {j.status === 'completed' ? 'arrived' : 'expected arrival'} {fmtTime(j.projected_arrival)}.</p>
              {j.sla_status === 'late' && <p>{j.status === 'completed' ? 'Arrived' : 'Late by'} {(j.delay_estimate_s / 60).toFixed(1)} min{j.status === 'completed' ? ' after the window ended' : ''}.</p>}
              {j.suggestion && <p className="note">{humanize(j.suggestion)}</p>}
            </li>
          ))}
        </ul>
      )}
    </Gate>
  )
}

// ----------------------------------------------------------------------------- vehicles
function HealthDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const load = useRest(() => api.health(id), 5000)
  return (
    <Gate load={load}>
      {({ health: h }: { health: Health } & Opt) => {
        const rows: [string, string][] = [
          ['Engine', `${h.engine.engine_temp_c} C`], ['Coolant', `${h.engine.coolant_temp_c} C`], ['Oil', `${h.engine.oil_temp_c} C`],
          ['Transmission', `${h.transmission_temp_c} C`], ['Front brake', `${h.brakes.brake_temp_front_c} C`], ['Rear brake', `${h.brakes.brake_temp_rear_c} C`],
          ['Front pad wear', `${h.brakes.brake_pad_wear_front_pct} %`], ['Rear pad wear', `${h.brakes.brake_pad_wear_rear_pct} %`],
          ['Fault codes', h.diagnostic_trouble_codes.length ? h.diagnostic_trouble_codes.join(', ') : 'none'],
          ['Tyres', Object.entries(h.tyres_psi).map(([k, v]) => `${k.replace('_', ' ')} ${v} psi`).join(', ')],
        ]
        const w = h.wear
        return (
          <section className="entry" aria-label={vehicleName(h.asset_id)}>
            <header className="entry-head"><h3 title={idTitle(h.asset_id)}>{vehicleName(h.asset_id)}</h3><button className="btn" onClick={onClose}>Close</button></header>
            {h.breaches.length > 0 && <p className="note">Needs attention: {h.breaches.map((b) => `${b.label.toLowerCase()} ${b.value} C (${b.level})`).join(', ')}.</p>}
            <dl className="grid">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className="num">{v}</dd></div>)}</dl>
            <p className="sub">Wear per km by road quality ({w.unit.replace(/_pct$/, ' %').replace(/_/g, ' ')}): {Object.entries(w.per_km_by_road_class).map(([c, v]) => `${c} ${v}`).join(', ')}. About {w.km_on_poor_road} km driven on poor road. {humanize(w.attribution)}.</p>
          </section>
        )
      }}
    </Gate>
  )
}

export function VehiclesPanel({ asset, onSelect }: { asset: string | null; onSelect: (id: string | null) => void }) {
  const maint = useRest(api.maintenance, 5000)
  const idle = useRest(api.idle, 5000)
  return (
    <>
      {asset && <HealthDetail id={asset} onClose={() => onSelect(null)} />}
      <h3>Maintenance</h3>
      <Gate load={maint}>
        {(d) => (
          <table className="table">
            <thead><tr><th>Vehicle</th><th>Status</th><th>Needs attention</th><th>Fault codes</th></tr></thead>
            <tbody>
              {d.vehicles.map((v: MaintenanceVehicle) => (
                <tr key={v.asset_id} className={asset === v.asset_id ? 'sel' : undefined}>
                  <td><button className="link" onClick={() => onSelect(v.asset_id)} aria-pressed={asset === v.asset_id} title={idTitle(v.asset_id)}>{vehicleName(v.asset_id)}</button></td>
                  <td><Status s={v.status} /></td>
                  <td className="sub">{v.breaches.length ? v.breaches.map((b) => b.label.toLowerCase()).join(', ') : 'none'}</td>
                  <td className="sub num">{v.dtc.length ? v.dtc.join(', ') : 'none'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Gate>
      <h3>Idle report</h3>
      <Gate load={idle}>
        {(d) => (
          <>
            <table className="table">
              <thead><tr><th>Vehicle</th><th className="r">Idle</th><th className="r">Over allowance</th><th className="r">Fuel wasted</th></tr></thead>
              <tbody>
                {d.rows.map((r: IdleRow) => (
                  <tr key={r.asset_id}>
                    <td title={idTitle(r.asset_id)}>{vehicleName(r.asset_id)}<span className="sub">{r.status === 'excess' ? 'Idling too long' : 'Within allowance'}</span></td>
                    <td className="r num">{Math.round(r.idle_s / 60)} min</td>
                    <td className="r num">{Math.round(r.excess_idle_s / 60)} min</td>
                    <td className="r num">{r.fuel_waste_l.toFixed(2)} L</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="sub">Expected idle is time at a planned stop. Total fuel wasted {d.total_fuel_waste_l?.toFixed(2)} L. {humanize(d.note)}</p>
          </>
        )}
      </Gate>
    </>
  )
}

// ------------------------------------------------------------------------ pipeline, truth
export function PipelinePanel() {
  const pipe = useRest(api.pipeline, 5000)
  const truth = useRest(api.truth, 10_000)
  return (
    <>
      <h3>Pipeline health</h3>
      <Gate load={pipe}>
        {(d) => (
          <>
            <dl className="grid">
              <div><dt>BFF data feed</dt><dd className="num">{d.bff.connected ? 'connected' : 'not connected'}</dd></div>
              <div><dt>Last message</dt><dd className="num">{d.bff.last_message_age_s === null ? 'no data' : `${d.bff.last_message_age_s} s ago`}</dd></div>
              <div><dt>Applied</dt><dd className="num">{Object.entries(d.bff.applied).map(([k, v]) => `${k} ${v}`).join(', ') || 'none'}</dd></div>
              <div><dt>Dropped</dt><dd className="num">{Object.entries(d.bff.dropped).map(([k, v]) => `${k} ${v}`).join(', ') || 'none'}</dd></div>
            </dl>
            {d.stages.length > 0 && (
              <table className="table">
                <thead><tr><th>Stage</th><th className="r">In</th><th className="r">Out</th><th className="r">Dropped</th></tr></thead>
                <tbody>{d.stages.map((s) => <tr key={s.name}><td>{s.name}</td><td className="r num">{s.in}</td><td className="r num">{s.out}</td><td className="r num">{s.dropped}</td></tr>)}</tbody>
              </table>
            )}
            <p className="sub">{d.note}</p>
          </>
        )}
      </Gate>
      <h3>Truth versus detected</h3>
      <Gate load={truth}>
        {(d) => (
          <>
            <p className="note">{d.label}</p>
            <table className="table">
              <thead><tr><th>Segment</th><th>Simulator truth</th><th>Detected</th><th>Result</th></tr></thead>
              <tbody>
                {d.rows.map((r) => (
                  <tr key={r.segment_id}>
                    <td>{r.segment_id}</td><td>{CLASS_LABEL[r.true_quality]}</td>
                    <td>{CLASS_LABEL[r.detected_class]}{r.freshness === 'stale' ? ', stale' : ''}</td>
                    <td>{r.agrees === null ? 'Not detected' : r.agrees ? 'Match' : 'Mismatch'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {d.summary && <p className="sub num">{d.summary.correct} match, {d.summary.wrong} mismatch, {d.summary.undetected} not detected, of {d.summary.total}.</p>}
          </>
        )}
      </Gate>
    </>
  )
}
