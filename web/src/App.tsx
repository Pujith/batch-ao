import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { isDemo } from '@shared/api'
import { hazardName, humanize, idTitle, segmentName, vehicleName } from '@shared/names'
import { ageLabel, CLASS_LABEL, fmtMetres, fmtTime } from '@shared/format'
import type { Alert, Hazard, Segment } from '@shared/types'
import { DeliveriesPanel, highlightFor, PipelinePanel, RoutesPanel, useJobsForMap, VehiclesPanel } from './panels'
import { SurveyMap } from './SurveyMap'
import { Tour } from './Tour'
import { useFleetData, type Load } from './useFleetData'

type Tab = 'segments' | 'hazards' | 'routes' | 'deliveries' | 'vehicles' | 'alerts'
const TABS: { id: Tab; label: string }[] = [
  { id: 'segments', label: 'Roads' },
  { id: 'hazards', label: 'Hazards' },
  { id: 'routes', label: 'Routes' },
  { id: 'deliveries', label: 'Deliveries' },
  { id: 'vehicles', label: 'Vehicles' },
  { id: 'alerts', label: 'Alerts' },
]

interface ViewState { tab: Tab; seg: string | null; job: string | null; route: string | null; asset: string | null }

// State lives in the URL hash, for example #tab=routes&job=JOB_9920&route=R_B
function readHash(): ViewState {
  const p = new URLSearchParams(window.location.hash.slice(1))
  const tab = p.get('tab') as Tab | null
  return {
    tab: tab && TABS.some((t) => t.id === tab) ? tab : 'segments',
    seg: p.get('seg'), job: p.get('job'), route: p.get('route'), asset: p.get('asset'),
  }
}

function useHashState() {
  const [state, setState] = useState(readHash)
  useEffect(() => {
    const on = () => setState(readHash())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  const set = (next: Partial<ViewState>) => {
    const merged = { ...state, ...next }
    const p = new URLSearchParams()
    for (const [k, v] of Object.entries(merged)) if (v) p.set(k, v)
    window.location.hash = p.toString()
  }
  return [state, set] as const
}

const SOURCE_TEXT: Record<string, { label: string; tip: string }> = {
  kafka: { label: 'Synthetic scenario via Kafka', tip: 'Simulated trucks, read live from the pipeline.' },
  replay: { label: 'Synthetic scenario, file replay', tip: 'Simulated trucks, replayed from a file.' },
  mock: { label: 'Mock data, synthetic', tip: 'Made-up sample data.' },
}

function SourceChip({ source }: { source: string }) {
  const t = SOURCE_TEXT[source] ?? { label: source, tip: '' }
  return (
    <span className="chip chip-mock tipped" tabIndex={0} data-tour="source" aria-describedby="source-tip">
      {t.label}
      <span className="tip" role="tooltip" id="source-tip">{t.tip}</span>
    </span>
  )
}

function minutes(sec: number): string {
  const m = Math.max(1, Math.round(sec / 60))
  return m === 1 ? '1 min' : `${m} min`
}

/** Plain, calm wording that gets more specific the longer data has been missing. No warning colours: this is a waiting state. */
function waitingText(ageS: number): string {
  if (ageS < 300) return `Waiting for new data. Last update ${minutes(ageS)} ago.`
  if (ageS < 1800) return `No new data for ${minutes(ageS)}. The numbers below are the last known values.`
  return `Data stopped ${minutes(ageS)} ago, so what you see is out of date. The simulator may have finished. Start a new run to see live updates.`
}

function WaitingBanner({ ageS, receivedAt }: { ageS: number; receivedAt: number }) {
  const [now, setNow] = useState(Date.now())
  const [dismissed, setDismissed] = useState(false)
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(id) }, [])
  const age = ageS + Math.max(0, now - receivedAt) / 1000 // keeps counting between snapshots
  useEffect(() => { if (ageS < 60) setDismissed(false) }, [ageS]) // data flowed again: show next time it stops
  if (dismissed || age < 60) return null
  return (
    <p className="banner banner-wait" role="status">
      <span>{waitingText(age)}</span>
      <button className="link" onClick={() => setDismissed(true)}>Dismiss</button>
    </p>
  )
}

/** Demo mode is the URL's ?demo=1; switching reloads the page so every view starts clean. */
function demoUrl(on: boolean): string {
  const u = new URL(window.location.href)
  if (on) u.searchParams.set('demo', '1'); else u.searchParams.delete('demo')
  if (!u.hash) u.hash = '#tab=segments' // an empty hash would show the landing page
  return u.toString()
}

function DemoToggle() {
  return isDemo()
    ? <a className="chip demo-btn" href={demoUrl(false)}>Exit demo</a>
    : <a className="chip demo-btn" href={demoUrl(true)} title="See the app with every feature filled in with simulated trucks">Try demo</a>
}

function DemoBanner() {
  if (!isDemo()) return null
  return (
    <p className="banner banner-wait" role="status">
      <span><strong>Demo mode.</strong> Simulated trucks, roads, deliveries and alerts, so you can see every feature. This is not your real fleet.</span>
      <a className="link" href={demoUrl(false)}>Exit demo</a>
    </p>
  )
}

function DebugButton() {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])
  return (
    <>
      <button className="chip debug-btn" onClick={() => setOpen(true)} title="Technical details for developers">Debug</button>
      {open && (
        <div className="modal" role="dialog" aria-modal="true" aria-labelledby="debug-title" onClick={() => setOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <header className="modal-head">
              <h2 id="debug-title">Debug: pipeline health and truth check</h2>
              <button className="btn" onClick={() => setOpen(false)} autoFocus>Close</button>
            </header>
            <div className="modal-body"><PipelinePanel /></div>
          </div>
        </div>
      )}
    </>
  )
}

function Region<T>({ load, empty, children }: { load: Load<T>; empty?: (d: T) => boolean; children: (d: T) => ReactNode }) {
  if (load.status === 'loading')
    return <div className="skeleton" aria-busy="true"><span /><span /><span /></div>
  if (load.status === 'error')
    return <p className="state state-error" role="alert">Could not load data from the API ({load.message}). It retries every few seconds.</p>
  if (empty?.(load.data)) return <p className="state"><strong>Nothing to show yet.</strong> Results appear when trucks are driving and the pipeline publishes evidence. This page updates by itself.</p>
  return <>{children(load.data)}</>
}

const ClassKey = ({ c, stale }: { c: Segment['rqi']['class']; stale?: boolean }) => (
  <span className={`key key-${c}${stale ? ' key-stale' : ''}`} aria-hidden="true" />
)

const TILE_HELP: Record<string, string> = {
  'Vehicles live': 'Trucks that sent a position recently.',
  'Poor roads': 'Roads currently rated Poor, based on recent trucks.',
  'Active hazards': 'Poor stretches flagged to warn approaching trucks.',
  'Deliveries at risk': 'Deliveries predicted to miss, or already past, their time window.',
  'Maintenance alerts': 'Vehicles that need servicing, from health data.',
  'Idle vehicles': 'Vehicles idling longer than the allowed time.',
  'Out-of-date roads': 'Roads with no recent truck data. They are not assumed repaired.',
}

function Tiles({ d }: { d: ReturnType<typeof useFleetData> }) {
  const m = d.metrics.status === 'ready' ? d.metrics.data : null
  const caps = d.meta?.capabilities
  const off = (cap: string, what: string) => (caps?.[cap] === false ? `${what} stage not deployed` : undefined)
  const items: [string, string | number | null, string, string?][] = [
    ['Vehicles live', d.streamed ? d.vehicles.length : null, 'vehicles'],
    ['Poor roads', m?.poor_segments ?? null, 'from recent trucks'],
    ['Active hazards', m?.active_hazards ?? null, 'hazards', off('hazards', 'hazard')],
    ['Deliveries at risk', m?.deliveries_at_risk ?? null, 'at risk or late', off('jobs', 'delivery')],
    ['Maintenance alerts', m?.maintenance_alerts ?? null, 'vehicles', off('health', 'health')],
    ['Idle vehicles', m?.idle_vehicles ?? null, 'excess idle', off('idle', 'idle')],
    ['Out-of-date roads', m?.stale_segments ?? null, 'no recent data'],
  ]
  return (
    <section className="tiles" aria-label="Summary" data-tour="tiles">
      {items.map(([label, value, unit, why]) => {
        const off = value === null && !!why
        return (
          <div className={`tile${off ? ' tile-off' : ''}`} key={label} title={TILE_HELP[label]}>
            <span className="tile-label">{label}</span>
            <span className="tile-value num">{value ?? (off ? 'Coming soon' : 'no data')}</span>
            <span className="tile-unit">{value === null ? (off ? 'Not part of the pipeline yet' : 'waiting for data') : unit}</span>
          </div>
        )
      })}
    </section>
  )
}

function SegmentTable({ segs, nowIso, selected, onSelect }: { segs: Segment[]; nowIso: string; selected: string | null; onSelect: (id: string) => void }) {
  const order = { poor: 0, degraded: 1, unknown: 2, good: 3 } as const
  const rows = [...segs].sort((a, b) => order[a.rqi.class] - order[b.rqi.class])
  return (
    <table className="table">
      <thead>
        <tr><th>Road</th><th>Quality</th><th className="r">Score</th><th>Last seen</th></tr>
      </thead>
      <tbody>
        {rows.map((s) => (
          <tr key={s.segment_id} className={selected === s.segment_id ? 'sel' : undefined}>
            <td>
              <button className="link" onClick={() => onSelect(s.segment_id)} aria-pressed={selected === s.segment_id} title={idTitle(s.segment_id)}>{segmentName(s.segment_id)}</button>
              <span className="sub">{s.road_type}{s.route_only ? ', route only' : ''}, {s.length_km.toFixed(1)} km</span>
            </td>
            <td><ClassKey c={s.rqi.class} stale={s.rqi.freshness === 'stale'} />{CLASS_LABEL[s.rqi.class]}{s.rqi.freshness === 'stale' ? ', stale' : ''}</td>
            <td className="r num">{s.rqi.rqi ?? 'no data'}</td>
            <td className="sub">{ageLabel(s.rqi.last_evidence_at, nowIso)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function SegmentDetail({ s, nowIso, hazard, onClose }: { s: Segment; nowIso: string; hazard?: Hazard; onClose: () => void }) {
  const r = s.rqi
  const e = r.evidence
  const rows: [string, string][] = [
    ['Quality', `${CLASS_LABEL[r.class]}${r.freshness !== 'fresh' ? `, ${r.freshness === 'stale' ? 'out of date' : r.freshness}` : ''}`],
    ['Road score', r.rqi === null ? 'no data (unknown or out of date)' : `${r.rqi} of 100`],
    ['Confidence', r.confidence === null ? 'no data' : `${Math.round(r.confidence * 100)} % (an estimate)`],
    ['Last seen', `${fmtTime(r.last_evidence_at)}, ${ageLabel(r.last_evidence_at, nowIso)}`],
    ['Last known quality', r.last_observed_class ? `${CLASS_LABEL[r.last_observed_class]}${r.last_observed_rqi !== null ? `, score ${r.last_observed_rqi}` : ''}` : 'none'],
    ['Trucks seen', `${e.n_vehicles} trucks, ${e.n_passes} passes`],
    ['Speed vs normal', e.speed_drop_ratio === null ? 'no data' : `${Math.round(e.speed_drop_ratio * 100)} % of the trucks' own usual speed`],
    ['Normal speed', e.baseline_kmh === null ? 'no data' : `${e.baseline_kmh.toFixed(1)} km/h`],
    ['Traffic', e.density === null ? 'no data' : `${e.density.toFixed(1)} vehicles per km`],
    ['Length', `${s.length_km.toFixed(2)} km, heading ${s.direction_id}`],
  ]
  return (
    <section className="entry" aria-label={segmentName(s.segment_id)}>
      <header className="entry-head">
        <h3 title={idTitle(s.segment_id)}>{segmentName(s.segment_id)}</h3>
        <button className="btn" onClick={onClose}>Close</button>
      </header>
      <p className="why">{humanize(r.reason)}</p>
      <dl className="grid">
        {rows.map(([k, v]) => (<div key={k}><dt>{k}</dt><dd className="num">{v}</dd></div>))}
      </dl>
      {r.freshness === 'stale' && <p className="note">No recent truck data. That does not mean the road was repaired, so the last known quality is shown for reference only.</p>}
      {hazard && <p className="note">{hazardName(hazard.geofence_id)}: {hazard.status === 'stale' ? 'out of date' : hazard.status}.</p>}
      <p className="sub">Scoring version {r.algo_version}. Thresholds are proposed, not validated.</p>
    </section>
  )
}

function HazardList({ hazards, nowIso, onSelect }: { hazards: Hazard[]; nowIso: string; onSelect: (id: string) => void }) {
  return (
    <ul className="list">
      {hazards.map((h) => (
        <li key={h.geofence_id}>
          <div className="row-head">
            <button className="link" onClick={() => onSelect(h.segments[0])} title={idTitle(h.geofence_id)}>{hazardName(h.geofence_id)}</button>
            <span className={`chip chip-${h.status}`}>{h.status}</span>
          </div>
          <p className="sub">{h.segments.map(segmentName).join(', ')}, {fmtMetres(h.length_m)}, heading {h.direction_id}. Last seen {ageLabel(h.last_evidence_at, nowIso)}{h.freshness === 'stale' ? ', out of date' : ''}.</p>
          {h.status === 'active' && (
            <p className="sub">{h.approaching.length === 0 ? 'No vehicle approaching.' : 'Approaching: ' + h.approaching.map((a) => `${vehicleName(a.asset_id)} in ${fmtMetres(a.distance_to_hazard_m)}`).join(', ')}</p>
          )}
          {h.status === 'stale' && <p className="sub">Out-of-date data. Not shown as cleared.</p>}
        </li>
      ))}
    </ul>
  )
}

const ALERT_LABEL = { hazard_ahead: 'Bad road ahead', sla_risk: 'Delivery', maintenance: 'Maintenance', idle: 'Idle' } as const

function AlertFeed({ alerts, nowIso }: { alerts: Alert[]; nowIso: string }) {
  if (alerts.length === 0) return <p className="state"><strong>No open alerts.</strong> Everything being watched is within its limits. New alerts appear here by themselves.</p>
  return (
    <ul className="list">
      {alerts.map((a) => (
        <li key={a.alert_id}>
          <div className="row-head">
            <strong title={idTitle(a.asset_id)}>{vehicleName(a.asset_id)}</strong>
            <span className={`chip chip-${a.severity}`}>{a.severity}</span>
          </div>
          <p><span className="sub">{ALERT_LABEL[a.alert_type]}.</span> {humanize(a.message)}</p>
          {a.alert_type === 'hazard_ahead' && (
            <p className="sub">{a.distance_to_hazard_m !== null ? `${fmtMetres(a.distance_to_hazard_m)} ahead` : 'Distance unknown'}, heading {a.direction_id}. Last seen {ageLabel(a.last_evidence_at, nowIso)}.</p>
          )}
          {a.suggestion && <p className="note">{humanize(a.suggestion)}</p>}
        </li>
      ))}
    </ul>
  )
}

function Legend() {
  return (
    <ul className="legend" aria-label="Road class legend">
      {(['good', 'degraded', 'poor', 'unknown'] as const).map((c) => (
        <li key={c}><ClassKey c={c} />{CLASS_LABEL[c]}</li>
      ))}
      <li><ClassKey c="unknown" stale />Stale evidence</li>
      <li><span className="sym sym-disc" aria-hidden="true" />Heavy vehicle</li>
      <li><span className="sym sym-diamond" aria-hidden="true" />Light vehicle</li>
    </ul>
  )
}

export default function App() {
  const d = useFleetData()
  const [{ tab, seg, job, route, asset }, setHash] = useHashState()
  const jobsForMap = useJobsForMap(tab === 'routes')
  const highlight = tab === 'routes' ? highlightFor(jobsForMap, job, route) : []
  const nowIso = d.meta?.scenario_now ?? new Date().toISOString()
  const segs = d.segments.status === 'ready' ? d.segments.data : []
  const hazards = d.hazards.status === 'ready' ? d.hazards.data : []
  const selected = segs.find((s) => s.segment_id === seg) ?? null

  const receivedAt = useMemo(() => Date.now(), [d.meta]) // when the latest snapshot arrived
  const streamText = { connecting: 'Connecting', live: 'Live', reconnecting: 'Reconnecting' }[d.stream]

  return (
    <div className="app">
      <Tour />
      <header className="top">
        <div className="brand">
          <h1>Batch-AO fleet manager</h1>
          <p className="sub">Road quality from fleet speed behaviour. Times in IST.</p>
          <p className="purpose">See which roads your trucks drive on are good or bad, worked out from how trucks slow down, and which deliveries that puts at risk.</p>
        </div>
        <div className="status">
          <a className="sub" href="#">About Batch-AO</a>
          <span className={`chip chip-stream-${d.stream}`} role="status">{streamText}</span>
          <span className="sub num">Last event {d.streamed ? fmtTime(d.meta?.scenario_now) : 'no data'}</span>
          {d.meta?.source && <SourceChip source={d.meta.source} />}
          <DemoToggle />
          <DebugButton />
        </div>
      </header>

      <DemoBanner />

      {d.stream === 'reconnecting' && (
        <p className="banner banner-wait" role="status">Live updates paused. Reconnecting now. What you see is the last known data.</p>
      )}

      {d.meta?.kafka && !d.meta.kafka.connected && (
        <p className="banner" role="alert">Live data is unavailable right now. The numbers below are the last known values and will update when the connection is back.</p>
      )}
      {d.meta?.kafka?.connected && d.meta.kafka.last_message_age_s != null && (
        <WaitingBanner ageS={d.meta.kafka.last_message_age_s} receivedAt={receivedAt} />
      )}
      {d.meta?.source === 'kafka' && d.meta.has_data === false && d.meta.kafka?.connected && (
        <p className="banner" role="status">Connected to Kafka, waiting for the first matched positions and RQI records.</p>
      )}

      <Tiles d={d} />

      <main className="main">
        <section className="map-wrap" aria-label="Road map" data-tour="map">
          <Region load={d.segments} empty={(s) => s.length === 0}>
            {(s) => <SurveyMap segments={s} hazards={hazards} vehicles={d.vehicles} selected={seg} highlight={highlight} onSelect={(id) => setHash({ seg: id, tab: 'segments' })} />}
          </Region>
          <Legend />
        </section>

        <aside className="side">
          <div role="tablist" className="tabs" aria-label="Views" data-tour="tabs">
            {TABS.map((t) => (
              <button key={t.id} role="tab" aria-selected={tab === t.id} className="tab" onClick={() => setHash({ tab: t.id })}>{t.label}</button>
            ))}
          </div>
          <div className="panel" role="tabpanel">
            {tab === 'segments' && (
              <>
                {selected && <SegmentDetail s={selected} nowIso={nowIso} hazard={hazards.find((h) => h.segments.includes(selected.segment_id))} onClose={() => setHash({ seg: null })} />}
                <Region load={d.segments} empty={(s) => s.length === 0}>
                  {(s) => <SegmentTable segs={s} nowIso={nowIso} selected={seg} onSelect={(id) => setHash({ seg: id })} />}
                </Region>
              </>
            )}
            {tab === 'hazards' && d.meta?.capabilities?.hazards === false && (
              <p className="state"><strong>Hazards are coming soon.</strong> That part of the pipeline is not switched on yet. Poor roads are already shown on the map and in Roads. <button className="link" onClick={() => setHash({ tab: 'segments' })}>Go to Roads</button></p>
            )}
            {tab === 'hazards' && d.meta?.capabilities?.hazards !== false && (
              <Region load={d.hazards} empty={(h) => h.length === 0}>
                {(h) => <HazardList hazards={h} nowIso={nowIso} onSelect={(id) => setHash({ seg: id, tab: 'segments' })} />}
              </Region>
            )}
            {tab === 'routes' && <RoutesPanel active job={job} route={route} onSelect={(j, r) => setHash({ job: j, route: r })} />}
            {tab === 'deliveries' && <DeliveriesPanel onOpen={(j) => setHash({ tab: 'routes', job: j, route: null })} />}
            {tab === 'vehicles' && <VehiclesPanel asset={asset} onSelect={(id) => setHash({ asset: id })} />}
            {tab === 'alerts' && d.meta?.capabilities?.alerts === false && (
              <p className="state"><strong>Alerts are coming soon.</strong> That part of the pipeline is not switched on yet. <button className="link" onClick={() => setHash({ tab: 'segments' })}>Go to Roads</button></p>
            )}
            {tab === 'alerts' && d.meta?.capabilities?.alerts !== false && <AlertFeed alerts={d.alerts} nowIso={nowIso} />}
          </div>
        </aside>
      </main>
    </div>
  )
}
