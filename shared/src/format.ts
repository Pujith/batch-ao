import type { RoadClass } from './types'

const ist = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
})
const istDay = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false,
})

/** Times are stored in UTC and shown in IST. */
export const fmtTime = (iso: string | null | undefined) => (iso ? `${ist.format(new Date(iso))} IST` : 'no data')
export const fmtDateTime = (iso: string | null | undefined) => (iso ? `${istDay.format(new Date(iso))} IST` : 'no data')

export function ageLabel(iso: string | null | undefined, nowIso: string): string {
  if (!iso) return 'no recent data'
  const s = Math.max(0, (new Date(nowIso).getTime() - new Date(iso).getTime()) / 1000)
  if (s < 90) return `${Math.round(s)} s ago`
  if (s < 5400) return `${Math.round(s / 60)} min ago`
  return `${(s / 3600).toFixed(1)} h ago`
}

export const fmtMetres = (m: number) => (m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`)

export const CLASS_LABEL: Record<RoadClass, string> = {
  good: 'Good', degraded: 'Degraded', poor: 'Poor', unknown: 'Unknown',
}
