import { useEffect, useMemo, useState } from 'react'
import { api, openStream, type StreamState } from '@shared/api'
import { ageLabel, CLASS_LABEL, fmtMetres, fmtTime } from '@shared/format'
import { humanize, jobName, routeName, segmentName, vehicleName } from '@shared/names'
import type { Alert, DriverMe, Health, IdleRow, Job, RoadClass, Vehicle } from '@shared/types'
import { Tour } from './Tour'

const CACHE_KEY = 'batch-ao-driver-last'

interface Cached { me: DriverMe | null; alerts: Alert[]; vehicle: Vehicle | null; at: string }

// Last known data is only a convenience; the screen must work when storage is blocked.
const readCache = (): Cached | null => {
  try { return JSON.parse(localStorage.getItem(CACHE_KEY) ?? 'null') as Cached | null } catch { return null }
}
const writeCache = (c: Cached) => { try { localStorage.setItem(CACHE_KEY, JSON.stringify(c)) } catch { /* ignore */ } }

function useOnline() {
  const [on, setOn] = useState(navigator.onLine)
  useEffect(() => {
    const a = () => setOn(true), b = () => setOn(false)
    window.addEventListener('online', a); window.addEventListener('offline', b)
    return () => { window.removeEventListener('online', a); window.removeEventListener('offline', b) }
  }, [])
  return on
}

// The vehicle lives in the URL (?vehicle=VAN_011); there is no login in this demo.
const initialVehicle = () => new URLSearchParams(window.location.search).get('vehicle') ?? 'TRUCK_001'

function RoadAhead({ me, hazardLegId }: { me: DriverMe; hazardLegId: string | null }) {
  const total = me.route.reduce((n, l) => n + l.length_m, 0)
  const here = me.vehicle.along_segment_m
  const markerPct = Math.min(100, (here / total) * 100)
  return (
    <section className="card" aria-label="Road ahead on your route" data-tour="road">
      <h2>Road ahead</h2>
      <div className="strip" role="img" aria-label={me.route.map((l) => `${segmentName(l.segment_id)} ${CLASS_LABEL[l.class]} ${fmtMetres(l.length_m)}`).join(', ')}>
        {me.route.map((l) => (
          <div key={l.segment_id} className={`leg leg-${l.class}${l.freshness === 'stale' ? ' leg-stale' : ''}${l.segment_id === hazardLegId ? ' leg-hazard' : ''}`} style={{ flexGrow: l.length_m }} />
        ))}
        <span className="you" style={{ left: `${markerPct}%` }} aria-hidden="true" />
      </div>
      <ul className="legs">
        {me.route.map((l) => (
          <li key={l.segment_id}>
            <span className={`key key-${l.class}`} aria-hidden="true" />
            <span>{segmentName(l.segment_id)}</span>
            <span className="sub">{CLASS_LABEL[l.class]}{l.freshness === 'stale' ? ', stale' : ''}</span>
            <span className="num r">{fmtMetres(l.length_m)}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

const SLA_TEXT = { on_track: 'On track', at_risk: 'At risk', late: 'Late', unknown: 'Unknown' } as const

/** D3 and D4: current delivery, projected arrival, recommended route and delay warning. */
function DeliveryCards({ job }: { job: Job }) {
  if (job.status === 'completed') {
    return (
      <section className="card" aria-label="Delivery finished">
        <h2>{jobName(job.job_id)} finished</h2>
        <p>{job.sla_status === 'late' ? `Arrived ${(job.delay_estimate_s / 60).toFixed(1)} min after the window ended.` : 'Arrived inside the delivery window.'}</p>
      </section>
    )
  }
  const rec = job.routes.find((r) => r.route_id === job.recommended_route_id) ?? job.routes[0]
  if (!rec) return <section className="card" aria-label="Route unavailable"><h2>{jobName(job.job_id)}</h2><p>{humanize(job.reason_summary)}</p></section>
  const warn = job.sla_status === 'late' || job.sla_status === 'at_risk'
  return (
    <>
      {warn && (
        <section className="alert" aria-live="assertive" aria-label="Delivery delay warning">
          <h2>{job.sla_status === 'late' ? 'Delivery will be late' : 'Delivery at risk'}</h2>
          <p>{jobName(job.job_id)}: {job.sla_status === 'late' ? `about ${(job.delay_estimate_s / 60).toFixed(1)} min after the window ends` : 'arrival is close to the end of the window'}.</p>
          {job.suggestion && <p className="sub">{humanize(job.suggestion)}</p>}
        </section>
      )}
      <section className="card" aria-label="Current delivery">
        <h2>{jobName(job.job_id)}</h2>
        <dl className="facts">
          <div><dt>Stop</dt><dd className="num">{job.current_stop_sequence} of {job.total_stops}</dd></div>
          <div><dt>Window ends</dt><dd className="num">{fmtTime(job.delivery_window_end)}</dd></div>
          <div><dt>Arrival</dt><dd className="num">{fmtTime(job.projected_arrival)}</dd></div>
        </dl>
        <p className="sub">Status: {SLA_TEXT[job.sla_status]}. Priority {job.delivery_priority}, {job.cargo_sensitivity} cargo.</p>
      </section>
      <section className="card" aria-label="Recommended route">
        <h2>Recommended: {routeName(rec.route_id)}</h2>
        <p>{humanize(job.reason_summary)}</p>
        <ul className="legs">
          {job.routes.map((r) => (
            <li key={r.route_id}>
              <span aria-hidden="true" />
              <span>{routeName(r.route_id)}{r.route_id === rec.route_id ? ', recommended' : ''}</span>
              <span className="sub">{SLA_TEXT[r.sla_status]}, {r.poor_km.toFixed(1)} km poor</span>
              <span className="num r">{r.eta_min.toFixed(1)} min</span>
            </li>
          ))}
        </ul>
        <p className="sub">Times and costs are estimates based on sample speeds.</p>
      </section>
    </>
  )
}

/** D5 and D6: vehicle warning and idle reminder. */
function VehicleCards({ health, idle }: { health: Health | null; idle: IdleRow | null }) {
  return (
    <>
      {health && health.status !== 'ok' && (
        <section className={health.status === 'critical' ? 'alert' : 'card'} aria-live="assertive" aria-label="Vehicle warning">
          <h2>{health.status === 'critical' ? 'Vehicle warning: stop safely' : 'Vehicle needs attention'}</h2>
          <p>{health.breaches.map((b) => `${b.label} ${b.value} C`).join(', ') || 'Fault code present'}.</p>
          {health.diagnostic_trouble_codes.length > 0 && <p>Fault code {health.diagnostic_trouble_codes.join(', ')}.</p>}
          <p className="sub">{health.status === 'critical' ? 'Stop safely and call the fleet manager.' : 'Tell the fleet manager at the next stop.'}</p>
        </section>
      )}
      {idle && idle.status === 'excess' && (
        <section className="card" aria-label="Idle reminder">
          <h2>Engine idling</h2>
          <p>Idle {Math.round(idle.excess_idle_s / 60)} min beyond the allowance, about {idle.fuel_waste_l.toFixed(2)} L of fuel. Switch the engine off when waiting.</p>
        </section>
      )}
    </>
  )
}

export default function App() {
  const online = useOnline()
  const [vehicleId, setVehicleId] = useState(initialVehicle)
  const cached = useMemo(readCache, [])
  const [me, setMe] = useState<DriverMe | null>(cached?.me ?? null)
  const [live, setLive] = useState<Vehicle | null>(cached?.vehicle ?? null)
  const [alerts, setAlerts] = useState<Alert[]>(cached?.alerts ?? [])
  const [stream, setStream] = useState<StreamState>('connecting')
  const [lastAt, setLastAt] = useState<string | null>(cached?.at ?? null)
  const [error, setError] = useState<string | null>(null)
  const [fresh, setFresh] = useState(false)
  const [job, setJob] = useState<Job | null>(null)
  const [veh, setVeh] = useState<{ health: Health | null; idle: IdleRow | null } | null>(null)
  const [opsOff, setOpsOff] = useState(false)
  const [liveIds, setLiveIds] = useState<string[] | null>(null)

  // Only vehicles that are sending data can be shown. If the chosen one is not live, switch to the first live one.
  useEffect(() => {
    let alive = true
    const poll = () => api.vehicles().then((r) => alive && setLiveIds(r.vehicles.map((v) => v.asset_id))).catch(() => undefined)
    poll()
    const id = setInterval(poll, 10_000)
    return () => { alive = false; clearInterval(id) }
  }, [])
  useEffect(() => {
    if (liveIds && liveIds.length > 0 && !liveIds.includes(vehicleId)) {
      setMe(null); setLive(null); setError(null); setVehicleId(liveIds[0])
    }
  }, [liveIds, vehicleId])

  useEffect(() => {
    const url = new URL(window.location.href)
    url.searchParams.set('vehicle', vehicleId)
    window.history.replaceState(null, '', url)
    let alive = true
    const load = () => api.driverMe(vehicleId).then((m) => { if (alive) { setMe(m); setError(null) } }).catch((e: Error) => alive && setError(e.message))
    load()
    const loadOps = () =>
      Promise.all([api.driverJob(vehicleId), api.driverVehicle(vehicleId)])
        .then(([j, v]) => {
          if (!alive) return
          setOpsOff(!j.available && !v.available)
          setJob(j.available ? j.job : null)
          setVeh(v.available ? { health: v.health, idle: v.idle } : null)
        })
        .catch(() => undefined) // optional views; the road screen keeps working without them
    loadOps()
    const opsId = setInterval(loadOps, 5000)
    const id = setInterval(load, 10_000)
    const close = openStream(
      (s) => {
        const mine = s.vehicles.find((v) => v.asset_id === vehicleId) ?? null
        setLive(mine); setAlerts(s.alerts); setLastAt(s.meta.scenario_now); setFresh(true)
      },
      (st) => { setStream(st); if (st !== 'live') setFresh(false) },
      vehicleId,
    )
    return () => { alive = false; clearInterval(id); clearInterval(opsId); close() }
  }, [vehicleId])

  useEffect(() => {
    if (me && lastAt && fresh) writeCache({ me, alerts, vehicle: live, at: lastAt })
  }, [me, alerts, live, lastAt, fresh])

  const vehicle = live ?? me?.vehicle ?? null
  const nowIso = lastAt ?? new Date().toISOString()
  const hazardAlert = alerts.find((a) => a.alert_type === 'hazard_ahead' && a.asset_id === vehicleId) ?? null
  const stale = !online || stream !== 'live' || !fresh
  const hazardLeg = hazardAlert?.context.segment_id ?? null
  const hazardLegInfo = me?.route.find((l) => l.segment_id === hazardLeg)
  const options = liveIds && liveIds.length > 0 ? liveIds : me?.vehicles ?? [vehicleId]
  const noneLive = liveIds !== null && liveIds.length === 0
  const sc = (c: RoadClass | undefined) => c ?? 'unknown'

  return (
    <div className="screen">
      <Tour />
      <header className="bar">
        <h1>Batch-AO driver</h1>
        <label className="field" data-tour="vehicle">
          <span>Vehicle</span>
          <select value={vehicleId} onChange={(e) => setVehicleId(e.target.value)}>
            {options.map((v) => <option key={v} value={v}>{vehicleName(v)}</option>)}
          </select>
        </label>
      </header>

      {stale && (
        <p className="banner" role="alert">
          {!online ? 'You are offline.' : stream === 'reconnecting' ? 'Reconnecting to live data.' : 'Waiting for live data.'}{' '}
          {lastAt ? `Showing last known data from ${fmtTime(lastAt)}. Warnings may be out of date.` : 'No data yet.'}
        </p>
      )}

      {error && !me && (noneLive || error.includes('404') ? (
        <p className="state" role="status">
          <strong>{noneLive ? 'No trucks are sending data right now.' : `${vehicleName(vehicleId)} is not live right now.`}</strong>{' '}
          {noneLive ? 'This screen updates by itself when a truck starts.' : 'Pick another vehicle above. This screen updates by itself.'}
        </p>
      ) : (
        <p className="state state-error" role="alert"><strong>Could not reach the server.</strong> Check your connection. Retrying automatically.</p>
      ))}
      {!me && !error && <div className="skeleton" aria-busy="true"><span /><span /><span /></div>}

      {me && (
        <>
          {hazardAlert ? (
            <section className={`alert${stale ? ' alert-stale' : ''}`} aria-live="assertive" aria-label="Bad road ahead" data-tour="status">
              <h2>Bad road ahead</h2>
              <p className="big num">{hazardAlert.distance_to_hazard_m !== null ? fmtMetres(hazardAlert.distance_to_hazard_m) : 'no data'}</p>
              <p>{hazardAlert.context.segment_id ? segmentName(hazardAlert.context.segment_id) : 'Road ahead'}{hazardLegInfo ? `, ${fmtMetres(hazardLegInfo.length_m)} of ${CLASS_LABEL[sc(hazardLegInfo.class)].toLowerCase()} road` : ''}, {hazardAlert.direction_id}.</p>
              <p className="sub">Last seen {ageLabel(hazardAlert.last_evidence_at, nowIso)}. Slow down and keep distance.</p>
            </section>
          ) : me.route[0]?.class === 'poor' && me.route[0].segment_id === vehicle?.segment_id ? (
            <section className="alert" aria-live="assertive" aria-label="On a bad road" data-tour="status">
              <h2>You are on a bad road</h2>
              <p>{vehicle?.segment_id ? segmentName(vehicle.segment_id) : 'This road'}, {CLASS_LABEL.poor.toLowerCase()} surface, {fmtMetres(me.route[0].length_m)} long.</p>
              <p className="sub">Keep speed low and watch for damage to cargo and tyres.</p>
            </section>
          ) : me.meta.capabilities?.hazards === false ? (
            <section className="card" aria-label="Hazard warnings unavailable" data-tour="status">
              <h2>Hazard warnings not available</h2>
              <p className="sub">Hazard warnings are not switched on yet, so this app cannot warn you about bad roads ahead. The road quality below comes from recent trucks.</p>
            </section>
          ) : (
            <section className="card calm" aria-label="No hazard ahead" data-tour="status">
              <h2>Road ahead looks OK</h2>
              <p className="sub">No active hazard zone within warning distance on your route. Unknown roads are not guaranteed good.</p>
            </section>
          )}

          {job && <DeliveryCards job={job} />}
          {veh && <VehicleCards health={veh.health} idle={veh.idle} />}
          {opsOff && (
            <section className="card" aria-label="Delivery and vehicle information unavailable">
              <h2>Delivery and vehicle information</h2>
              <p className="sub">Delivery and vehicle information is not switched on yet, so nothing is shown rather than made-up values.</p>
            </section>
          )}

          <RoadAhead me={me} hazardLegId={hazardLeg} />

          <section className="card" aria-label="Vehicle" data-tour="truck">
            <h2>{vehicleName(vehicleId)}</h2>
            <dl className="facts">
              <div><dt>Speed</dt><dd className="num">{vehicle ? `${vehicle.speed_kmh} km/h` : 'no data'}</dd></div>
              <div><dt>On road</dt><dd>{vehicle?.segment_id ? segmentName(vehicle.segment_id) : 'no data'}</dd></div>
              <div><dt>Last update</dt><dd className="num">{fmtTime(lastAt)}</dd></div>
            </dl>
          </section>
        </>
      )}

      <footer className="foot sub">{me?.meta.source === 'kafka' ? 'Synthetic scenario data via Kafka.' : me?.meta.source === 'replay' ? 'Synthetic scenario, file replay.' : 'Mock data, synthetic.'} Times in IST.</footer>
    </div>
  )
}
