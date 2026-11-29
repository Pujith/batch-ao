import { useMemo } from 'react'
import { makeProjector, type LatLon } from '@shared/geo'
import type { Hazard, Segment, Vehicle } from '@shared/types'
import { segmentName, segmentShortName, vehicleName } from '@shared/names'

const W = 1000
const H = 440

// A generated survey sheet, not a map tile: contour lines traced from a smooth deterministic field.
function height(x: number, y: number): number {
  return (
    Math.sin(x * 0.011 + 1.3) * Math.cos(y * 0.016 + 0.4) +
    0.6 * Math.sin(x * 0.027 - y * 0.019 + 2.1) +
    0.35 * Math.cos(x * 0.05 + y * 0.041)
  )
}

function contourPath(levels: number[]): string[] {
  const step = 10
  const cols = Math.ceil(W / step) + 1
  const rows = Math.ceil(H / step) + 1
  const g: number[][] = []
  for (let r = 0; r < rows; r++) {
    g.push([])
    for (let c = 0; c < cols; c++) g[r].push(height(c * step, r * step))
  }
  return levels.map((lv) => {
    const segs: string[] = []
    const lerp = (a: number, b: number) => (lv - a) / (b - a)
    for (let r = 0; r < rows - 1; r++) {
      for (let c = 0; c < cols - 1; c++) {
        const tl = g[r][c], tr = g[r][c + 1], br = g[r + 1][c + 1], bl = g[r + 1][c]
        const idx = (tl > lv ? 8 : 0) | (tr > lv ? 4 : 0) | (br > lv ? 2 : 0) | (bl > lv ? 1 : 0)
        if (idx === 0 || idx === 15) continue
        const x = c * step, y = r * step
        const top: [number, number] = [x + lerp(tl, tr) * step, y]
        const right: [number, number] = [x + step, y + lerp(tr, br) * step]
        const bottom: [number, number] = [x + lerp(bl, br) * step, y + step]
        const left: [number, number] = [x, y + lerp(tl, bl) * step]
        const pairs: Record<number, [number, number][][]> = {
          1: [[left, bottom]], 2: [[bottom, right]], 3: [[left, right]], 4: [[top, right]],
          5: [[left, top], [bottom, right]], 6: [[top, bottom]], 7: [[left, top]], 8: [[left, top]],
          9: [[top, bottom]], 10: [[top, right], [left, bottom]], 11: [[top, right]], 12: [[left, right]],
          13: [[bottom, right]], 14: [[left, bottom]],
        }
        for (const [a, b] of pairs[idx] ?? []) segs.push(`M${a[0].toFixed(1)} ${a[1].toFixed(1)}L${b[0].toFixed(1)} ${b[1].toFixed(1)}`)
      }
    }
    return segs.join('')
  })
}

const LEVELS = [-1.2, -0.8, -0.4, 0, 0.4, 0.8, 1.2]

interface Props {
  segments: Segment[]
  hazards: Hazard[]
  vehicles: Vehicle[]
  selected: string | null
  highlight?: string[]
  onSelect: (id: string) => void
}

export function SurveyMap({ segments, hazards, vehicles, selected, highlight = [], onSelect }: Props) {
  const contours = useMemo(() => contourPath(LEVELS), [])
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
      <g fill="none" stroke="var(--color-grid)" strokeWidth="1">
        {Array.from({ length: Math.floor(W / 50) }, (_, i) => <path key={`v${i}`} d={`M${i * 50} 0V${H}`} />)}
        {Array.from({ length: Math.floor(H / 50) }, (_, i) => <path key={`h${i}`} d={`M0 ${i * 50}H${W}`} />)}
      </g>
      <g fill="none" stroke="var(--color-contour)" strokeWidth="1" opacity="0.55">
        {contours.map((d, i) => <path key={i} d={d} strokeWidth={i % 3 === 0 ? 1.6 : 0.9} />)}
      </g>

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
