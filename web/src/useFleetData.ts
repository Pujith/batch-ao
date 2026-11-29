import { useEffect, useState } from 'react'
import { api, openStream, type StreamState } from '@shared/api'
import type { Alert, Hazard, Meta, Metrics, Segment, Vehicle } from '@shared/types'

export type Load<T> = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; data: T }

export interface FleetData {
  stream: StreamState
  meta: Meta | null
  segments: Load<Segment[]>
  hazards: Load<Hazard[]>
  metrics: Load<Metrics>
  vehicles: Vehicle[]
  alerts: Alert[]
  streamed: boolean
}

export function useRest<T>(fn: () => Promise<T>, everyMs: number, enabled = true): Load<T> {
  const [state, setState] = useState<Load<T>>({ status: 'loading' })
  useEffect(() => {
    if (!enabled) return
    let alive = true
    const run = () =>
      fn()
        .then((data) => alive && setState({ status: 'ready', data }))
        .catch((e: Error) => alive && setState((s) => (s.status === 'ready' ? s : { status: 'error', message: e.message })))
    run()
    const id = setInterval(run, everyMs)
    return () => {
      alive = false
      clearInterval(id)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled])
  return state
}

export function useFleetData(): FleetData {
  const segmentsRaw = useRest(api.segments, 10_000)
  const hazardsRaw = useRest(api.hazards, 5_000)
  const metricsRaw = useRest(api.metrics, 5_000)
  const [stream, setStream] = useState<StreamState>('connecting')
  const [meta, setMeta] = useState<Meta | null>(null)
  const [vehicles, setVehicles] = useState<Vehicle[]>([])
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [streamed, setStreamed] = useState(false)

  useEffect(
    () =>
      openStream(
        (s) => {
          setMeta(s.meta)
          setVehicles(s.vehicles)
          setAlerts(s.alerts)
          setStreamed(true)
        },
        setStream,
      ),
    [],
  )

  const pick = <R, T>(l: Load<R>, f: (r: R) => T): Load<T> =>
    l.status === 'ready' ? { status: 'ready', data: f(l.data) } : l

  return {
    stream,
    meta,
    segments: pick(segmentsRaw, (r) => r.segments),
    hazards: pick(hazardsRaw, (r) => r.hazards),
    metrics: metricsRaw,
    vehicles,
    alerts,
    streamed,
  }
}
