import { useEffect, useState, type ReactNode } from 'react'
import { ageLabel, CLASS_LABEL, fmtMetres, fmtTime } from '@shared/format'
import type { Alert, Hazard, Segment } from '@shared/types'
import { DeliveriesPanel, highlightFor, PipelinePanel, RoutesPanel, useJobsForMap, VehiclesPanel } from './panels'
import { SurveyMap } from './SurveyMap'
import { useFleetData, type Load } from './useFleetData'

type Tab = 'segments' | 'hazards' | 'routes' | 'deliveries' | 'vehicles' | 'alerts' | 'pipeline'
const TABS: { id: Tab; label: string }[] = [
  { id: 'segments', label: 'Road segments' },
  { id: 'hazards', label: 'Hazard zones' },
  { id: 'routes', label: 'Routes' },
  { id: 'deliveries', label: 'Deliveries' },
  { id: 'vehicles', label: 'Vehicles' },
  { id: 'alerts', label: 'Alerts' },
  { id: 'pipeline', label: 'Pipeline and truth' },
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

function Region<T>({ load, empty, children }: { load: Load<T>; empty?: (d: T) => boolean; children: (d: T) => ReactNode }) {
  if (load.status === 'loading')
    return <div className="skeleton" aria-busy="true"><span /><span /><span /></div>
  if (load.status === 'error')
    return <p className="state state-error" role="alert">Could not load data from the API ({load.message}). It retries every few seconds.</p>
  if (empty?.(load.data)) return <p className="state">Nothing to show yet. Results appear when the pipeline publishes evidence.</p>
  return <>{children(load.data)}</>
}

const ClassKey = ({ c, stale }: { c: Segment['rqi']['class']; stale?: boolean }) => (
  <span className={`key key-${c}${stale ? ' key-stale' : ''}`} aria-hidden="true" />
)

function Tiles({ d }: { d: ReturnType<typeof useFleetData> }) {
  const m = d.metrics.status === 'ready' ? d.metrics.data : null
  const caps = d.meta?.capabilities
  const off = (cap: string, what: string) => (caps?.[cap] === false ? `${what} stage not deployed` : undefined)
  const items: [string, string | number | null, string, string?][] = [
    ['Vehicles live', d.streamed ? d.vehicles.length : null, 'vehicles'],
    ['Poor segments', m?.poor_segments ?? null, 'fresh evidence'],
    ['Active hazard zones', m?.active_hazards ?? null, 'zones', off('hazards', 'hazard')],
    ['Deliveries at risk', m?.deliveries_at_risk ?? null, 'at risk or late', off('jobs', 'delivery')],
    ['Maintenance alerts', m?.maintenance_alerts ?? null, 'vehicles', off('health', 'health')],
    ['Idle vehicles', m?.idle_vehicles ?? null, 'excess idle', off('idle', 'idle')],
    ['Stale segments', m?.stale_segments ?? null, 'evidence expired'],
  ]
  return (
    <section className="tiles" aria-label="Summary">
      {items.map(([label, value, unit, why]) => (
        <div className="tile" key={label}>
          <span className="tile-label">{label}</span>
          <span className="tile-value num">{value ?? 'no data'}</span>
          <span className="tile-unit">{value === null ? why ?? 'waiting for data' : unit}</span>
        </div>
      ))}
    </section>
  )
}

function SegmentTable({ segs, nowIso, selected, onSelect }: { segs: Segment[]; nowIso: string; selected: string | null; onSelect: (id: string) => void }) {
  const order = { poor: 0, degraded: 1, unknown: 2, good: 3 } as const
  const rows = [...segs].sort((a, b) => order[a.rqi.class] - order[b.rqi.class])
  return (
    <table className="table">
      <thead>
        <tr><th>Segment</th><th>Quality</th><th className="r">RQI</th><th>Evidence</th></tr>
      </thead>
      <tbody>
        {rows.map((s) => (
          <tr key={s.segment_id} className={selected === s.segment_id ? 'sel' : undefined}>
            <td>
              <button className="link" onClick={() => onSelect(s.segment_id)} aria-pressed={selected === s.segment_id}>{s.segment_id}</button>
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
    ['Class', `${CLASS_LABEL[r.class]}${r.freshness !== 'fresh' ? `, ${r.freshness}` : ''}`],
    ['RQI', r.rqi === null ? 'no data (unknown or stale)' : `${r.rqi} of 100`],
    ['Confidence', r.confidence === null ? 'no data' : `${Math.round(r.confidence * 100)} % (heuristic, not a probability)`],
    ['Last evidence', `${fmtTime(r.last_evidence_at)}, ${ageLabel(r.last_evidence_at, nowIso)}`],
    ['Last observed class', r.last_observed_class ? `${CLASS_LABEL[r.last_observed_class]}${r.last_observed_rqi !== null ? ` at RQI ${r.last_observed_rqi}` : ''}` : 'none'],
    ['Vehicles, passes', `${e.n_vehicles} vehicles, ${e.n_passes} passes`],
    ['Speed ratio', e.speed_drop_ratio === null ? 'no data' : `${e.speed_drop_ratio.toFixed(2)} of own journey speed`],
    ['Baseline', e.baseline_kmh === null ? 'no data' : `${e.baseline_kmh.toFixed(1)} km/h`],
    ['Traffic density', e.density === null ? 'no data' : `${e.density.toFixed(1)} vehicles per km`],
    ['Length', `${s.length_km.toFixed(2)} km, ${s.direction_id}`],
  ]
  return (
    <section className="entry" aria-label={`Segment ${s.segment_id}`}>
      <header className="entry-head">
        <h3>{s.segment_id}</h3>
        <button className="btn" onClick={onClose}>Close</button>
      </header>
      <p className="why">{r.reason}</p>
      <dl className="grid">
        {rows.map(([k, v]) => (<div key={k}><dt>{k}</dt><dd className="num">{v}</dd></div>))}
      </dl>
      {r.freshness === 'stale' && <p className="note">Evidence expired. Silence does not mean the road was repaired, so the last observed class is kept for reference only.</p>}
      {hazard && <p className="note">Hazard zone {hazard.geofence_id}, episode {hazard.hazard_episode_id}: {hazard.status}.</p>}
      <p className="sub">Algorithm {r.algo_version}. Thresholds are proposed, not validated.</p>
    </section>
  )
}

function HazardList({ hazards, nowIso, onSelect }: { hazards: Hazard[]; nowIso: string; onSelect: (id: string) => void }) {
  return (
    <ul className="list">
      {hazards.map((h) => (
        <li key={h.geofence_id}>
          <div className="row-head">
            <button className="link" onClick={() => onSelect(h.segments[0])}>{h.geofence_id}</button>
            <span className={`chip chip-${h.status}`}>{h.status}</span>
          </div>
          <p className="sub">{h.segments.join(', ')}, {fmtMetres(h.length_m)}, {h.direction_id}. Evidence {ageLabel(h.last_evidence_at, nowIso)}, {h.freshness}.</p>
          {h.status === 'active' && (
            <p className="sub">{h.approaching.length === 0 ? 'No vehicle approaching.' : 'Approaching: ' + h.approaching.map((a) => `${a.asset_id} in ${fmtMetres(a.distance_to_hazard_m)}`).join(', ')}</p>
          )}
          {h.status === 'stale' && <p className="sub">Expired evidence. Not shown as cleared.</p>}
        </li>
      ))}
    </ul>
  )
}

const ALERT_LABEL = { hazard_ahead: 'Bad road ahead', sla_risk: 'Delivery', maintenance: 'Maintenance', idle: 'Idle' } as const

function AlertFeed({ alerts, nowIso }: { alerts: Alert[]; nowIso: string }) {
  if (alerts.length === 0) return <p className="state">No open alerts.</p>
  return (
    <ul className="list">
      {alerts.map((a) => (
        <li key={a.alert_id}>
          <div className="row-head">
            <strong>{a.asset_id}</strong>
            <span className={`chip chip-${a.severity}`}>{a.severity}</span>
          </div>
          <p><span className="sub">{ALERT_LABEL[a.alert_type]}.</span> {a.message}</p>
          {a.alert_type === 'hazard_ahead' && (
            <p className="sub">Route distance {a.distance_to_hazard_m !== null ? fmtMetres(a.distance_to_hazard_m) : 'no data'}, {a.direction_id}. Evidence {ageLabel(a.last_evidence_at, nowIso)}.</p>
          )}
          {a.suggestion && <p className="note">{a.suggestion}</p>}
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

  const streamText = { connecting: 'Connecting', live: 'Live', reconnecting: 'Reconnecting' }[d.stream]

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <h1>Batch-AO fleet manager</h1>
          <p className="sub">Road quality from fleet speed behaviour. Times in IST.</p>
        </div>
        <div className="status">
          <span className={`chip chip-stream-${d.stream}`} role="status">{streamText}</span>
          <span className="sub num">Last event {d.streamed ? fmtTime(d.meta?.scenario_now) : 'no data'}</span>
          {d.meta?.source === 'mock' && <span className="chip chip-mock" title={d.meta.note}>Mock data, synthetic</span>}
          {d.meta?.source === 'replay' && <span className="chip chip-mock" title={d.meta.note}>Synthetic scenario, file replay</span>}
          {d.meta?.source === 'kafka' && <span className="chip chip-mock" title={d.meta.note}>Synthetic scenario via Kafka</span>}
        </div>
      </header>

      {d.stream === 'reconnecting' && (
        <p className="banner" role="alert">Connection to the live stream dropped. Showing the last known data and retrying.</p>
      )}

      {d.meta?.kafka && !d.meta.kafka.connected && (
        <p className="banner" role="alert">The API cannot reach Kafka. Showing the last data it holds; nothing new will arrive until it reconnects.</p>
      )}
      {d.meta?.kafka?.connected && d.meta.kafka.last_message_age_s !== null && d.meta.kafka.last_message_age_s > 60 && (
        <p className="banner" role="status">No new pipeline messages for {Math.round(d.meta.kafka.last_message_age_s)} s. The run may have ended or a stage may be stalled.</p>
      )}
      {d.meta?.source === 'kafka' && d.meta.has_data === false && d.meta.kafka?.connected && (
        <p className="banner" role="status">Connected to Kafka, waiting for the first matched positions and RQI records.</p>
      )}

      <Tiles d={d} />

      <main className="main">
        <section className="map-wrap" aria-label="Road map">
          <Region load={d.segments} empty={(s) => s.length === 0}>
            {(s) => <SurveyMap segments={s} hazards={hazards} vehicles={d.vehicles} selected={seg} highlight={highlight} onSelect={(id) => setHash({ seg: id, tab: 'segments' })} />}
          </Region>
          <Legend />
        </section>

        <aside className="side">
          <div role="tablist" className="tabs" aria-label="Views">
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
              <p className="state">The hazard stage is not deployed yet, so no hazard zones are available. Poor roads are still visible on the map from RQI.</p>
            )}
            {tab === 'hazards' && d.meta?.capabilities?.hazards !== false && (
              <Region load={d.hazards} empty={(h) => h.length === 0}>
                {(h) => <HazardList hazards={h} nowIso={nowIso} onSelect={(id) => setHash({ seg: id, tab: 'segments' })} />}
              </Region>
            )}
            {tab === 'routes' && <RoutesPanel active job={job} route={route} onSelect={(j, r) => setHash({ job: j, route: r })} />}
            {tab === 'deliveries' && <DeliveriesPanel onOpen={(j) => setHash({ tab: 'routes', job: j, route: null })} />}
            {tab === 'vehicles' && <VehiclesPanel asset={asset} onSelect={(id) => setHash({ asset: id })} />}
            {tab === 'pipeline' && <PipelinePanel />}
            {tab === 'alerts' && d.meta?.capabilities?.alerts === false && (
              <p className="state">The alert stage is not deployed yet, so no alerts are available.</p>
            )}
            {tab === 'alerts' && d.meta?.capabilities?.alerts !== false && <AlertFeed alerts={d.alerts} nowIso={nowIso} />}
          </div>
        </aside>
      </main>
    </div>
  )
}
