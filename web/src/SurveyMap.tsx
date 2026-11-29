import { useMemo } from 'react'
import { makeProjector, type LatLon } from '@shared/geo'
import type { Hazard, Segment, Vehicle } from '@shared/types'
import { segmentName, segmentShortName, vehicleName } from '@shared/names'

const W = 1000
const H = 440

// Small grid cells (SVG pattern), no contour lines: the roads are the only thing on the sheet.
const GRID = 20

interface Props {
  segments: Segment[]
  hazards: Hazard[]
  vehicles: Vehicle[]
  selected: string | null
  highlight?: string[]
  onSelect: (id: string) => void
}

export function SurveyMap({ segments, hazards, vehicles, selected, highlight = [], onSelect }: Props) {
  const proj = useMemo(() => makeProjector(segments.map((s) => s.polyline as LatLon[]), W, H, 70), [segments])

  const roadStyle = (s: Segment) => {
    const stale = s.rqi.freshness === 'stale'
    switch (s.rqi.class) {
      case 'good': return { under: 'var(--color-green-soft)', stroke: 'var(--color-green)', width: 6, dash: undefined }
      case 'degraded': return { under: 'var(--color-paper-2)', stroke: 'var(--color-ink-2)', width: 6, dash: '14 8' }
      case 'poor': return { under: 'var(--color-accent)', stroke: 'var(--color-ink)', width: 5, dash: '0.1 9', cap: 'round' as const }
      default: return { under: 'var(--color-paper-2)', stroke: 'var(--color-muted)', width: stale ? 5 : 3, dash: stale ? '10 4 2 4' : undefined }
    }
  }

  return (
    <svg
      className="map"
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label="Road map with road quality, hazards and vehicles"
    >
      <rect width={W} height={H} fill="var(--color-sheet)" />
      <defs>
        <pattern id="map-grid" width={GRID} height={GRID} patternUnits="userSpaceOnUse">
          <path d={`M${GRID} 0H0V${GRID}`} fill="none" stroke="var(--color-grid)" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width={W} height={H} fill="url(#map-grid)" />

      {hazards.filter((h) => h.status === 'active' || h.status === 'stale').map((h) => {
        const xs = h.polyline.map((p) => proj.x(p[1])), ys = h.polyline.map((p) => proj.y(p[0]))
        const pad = 26
        const x = Math.min(...xs) - pad, y = Math.min(...ys) - pad
        const w = Math.max(...xs) - Math.min(...xs) + pad * 2, hh = Math.max(...ys) - Math.min(...ys) + pad * 2
        const active = h.status === 'active'
        return (
          <g key={h.geofence_id}>
            <rect x={x} y={y} width={w} height={hh} rx="18"
              fill={active ? 'var(--color-accent-soft)' : 'none'} fillOpacity="0.55"
              stroke="var(--color-ink)" strokeWidth="1.5" strokeDasharray={active ? '8 6' : '2 7'} />
            <text x={x + 10} y={y - 8} className="map-label">{active ? 'Hazard, active' : 'Hazard, out of date'}</text>
          </g>
        )
      })}

      {segments.map((s) => {
        const st = roadStyle(s)
        const d = proj.path(s.polyline as LatLon[])
        const mid = s.polyline[Math.floor(s.polyline.length / 2)]
        const isSel = selected === s.segment_id
        return (
          <g key={s.segment_id} className="road" tabIndex={0} role="button"
            aria-label={`${segmentName(s.segment_id)}, ${s.rqi.class} road, ${s.rqi.freshness}`}
            aria-pressed={isSel}
            onClick={() => onSelect(s.segment_id)}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(s.segment_id) } }}>
            {highlight.includes(s.segment_id) && <path d={d} stroke="var(--color-ink)" strokeWidth="18" fill="none" strokeLinecap="round" strokeDasharray="2 7" opacity="0.7" />}
            {isSel && <path d={d} stroke="var(--color-ink)" strokeWidth="22" opacity="0.18" fill="none" strokeLinecap="round" />}
            <path d={d} stroke="transparent" strokeWidth="26" fill="none" />
            <path d={d} stroke={st.under} strokeWidth={st.width + 8} fill="none" strokeLinecap="round" />
            <path d={d} stroke={st.stroke} strokeWidth={st.width} fill="none" strokeDasharray={st.dash} strokeLinecap={st.cap ?? 'butt'} />
            <text x={proj.x(mid[1])} y={proj.y(mid[0]) + 28} textAnchor="middle" className="map-label">{segmentShortName(s.segment_id)}</text>
          </g>
        )
      })}

      {vehicles.map((v) => {
        const x = proj.x(v.longitude), y = proj.y(v.latitude)
        return (
          <g key={v.asset_id} transform={`translate(${x.toFixed(1)} ${y.toFixed(1)})`} className="pin">
            {v.asset_class === 'heavy'
              ? <circle r="8" fill="var(--color-ink)" stroke="var(--color-sheet)" strokeWidth="2" />
              : <rect x="-7" y="-7" width="14" height="14" transform="rotate(45)" fill="var(--color-ink)" stroke="var(--color-sheet)" strokeWidth="2" />}
            <g transform={`translate(${x > W - 130 ? -(vehicleName(v.asset_id).length * 7.4 + 24) : 12} -12)`}>
              <rect width={vehicleName(v.asset_id).length * 7.4 + 12} height="20" rx="4" fill="var(--color-ink)" />
              <text x="6" y="14" className="pin-tag">{vehicleName(v.asset_id)}</text>
            </g>
          </g>
        )
      })}
    </svg>
  )
}
