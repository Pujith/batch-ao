import type {
  Alert, DriverMe, Hazard, Health, IdleRow, Job, MaintenanceVehicle, Meta, Metrics, PipelineStage, Segment, Snapshot,
  TruthRow, Vehicle, Wear,
} from './types'

/** Responses for stages that may not be deployed carry available:false and a reason. */
type Opt = { meta: Meta; available: boolean; reason?: string }

export type StreamState = 'connecting' | 'live' | 'reconnecting'

// Local development uses the Vite proxy; standalone production builds call the public API.
const DEFAULT_API_BASE = import.meta.env.DEV ? '' : 'https://road-qi-backend.onrender.com'
const BASE = ((import.meta.env.VITE_API_BASE as string | undefined) || DEFAULT_API_BASE)
  .trim()
  .replace(/\/$/, '')

/** Demo mode is the page URL's ?demo=1. It asks the API for its built-in synthetic data instead of live data. */
export const isDemo = (): boolean => new URLSearchParams(window.location.search).get('demo') === '1'
const withDemo = (path: string): string => (isDemo() ? path + (path.includes('?') ? '&' : '?') + 'demo=1' : path)

async function get<T>(path: string): Promise<T> {
  path = withDemo(path)
  const res = await fetch(BASE + path, { headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`${path} ${res.status}`)
  return (await res.json()) as T
}

export const api = {
  segments: () => get<{ meta: Meta; segments: Segment[] }>('/api/segments'),
  hazards: () => get<{ meta: Meta; hazards: Hazard[] }>('/api/hazards'),
  vehicles: () => get<{ meta: Meta; vehicles: Vehicle[] }>('/api/vehicles'),
  alerts: () => get<{ meta: Meta; alerts: Alert[] }>('/api/alerts'),
  metrics: () => get<Metrics>('/api/metrics'),
  driverMe: (vehicle: string) => get<DriverMe>(`/api/driver/me?vehicle=${encodeURIComponent(vehicle)}`),
  jobs: () => get<Opt & { jobs: Job[] }>('/api/jobs'),
  maintenance: () => get<Opt & { alerts: Alert[]; vehicles: MaintenanceVehicle[] }>('/api/maintenance'),
  idle: () =>
    get<Opt & { rows: IdleRow[]; idle_min_s?: number; total_fuel_waste_l?: number; note?: string }>('/api/idle'),
  health: (id: string) => get<Opt & { health: Health }>(`/api/vehicles/${encodeURIComponent(id)}/health`),
  wear: (id: string) => get<Opt & { wear: Wear }>(`/api/vehicles/${encodeURIComponent(id)}/wear`),
  truth: () =>
    get<Opt & { label?: string; rows: TruthRow[]; summary?: { correct: number; wrong: number; undetected: number; total: number } }>('/api/ground-truth'),
  pipeline: () =>
    get<Opt & { stages: PipelineStage[]; note?: string; bff: NonNullable<Meta['kafka']> }>('/api/pipeline-health'),
  driverJob: (vehicle: string) => get<Opt & { job: Job | null }>(`/api/driver/job?vehicle=${encodeURIComponent(vehicle)}`),
  driverVehicle: (vehicle: string) =>
    get<Opt & { health: Health | null; idle: IdleRow | null; alerts: Alert[] }>(`/api/driver/vehicle?vehicle=${encodeURIComponent(vehicle)}`),
}

/** Opens the SSE stream, reconnecting with backoff. Returns a close function. */
export function openStream(
  onSnapshot: (s: Snapshot) => void,
  onState: (s: StreamState) => void,
  vehicle?: string,
): () => void {
  let es: EventSource | null = null
  let closed = false
  let retry = 1000
  let timer: ReturnType<typeof setTimeout> | undefined
  let lastMsg = Date.now()
  const STALL_MS = 8000 // server sends a snapshot every 2 s; silence longer than this means a dead stream

  const reconnectLater = () => {
    if (closed || timer) return // a retry is already scheduled; never reset it
    es?.close()
    onState('reconnecting')
    timer = setTimeout(() => {
      timer = undefined
      connect()
    }, retry)
    retry = Math.min(retry * 2, 15000)
  }

  function connect() {
    if (closed) return
    onState('connecting')
    lastMsg = Date.now()
    es = new EventSource(BASE + withDemo(vehicle ? `/api/stream?vehicle=${encodeURIComponent(vehicle)}` : '/api/stream'))
    es.addEventListener('snapshot', (e) => {
      retry = 1000
      lastMsg = Date.now()
      onState('live')
      onSnapshot(JSON.parse((e as MessageEvent).data) as Snapshot)
    })
    es.onerror = reconnectLater
  }
  // Proxies and flaky networks can leave an EventSource open but silent, so also watch for stalls.
  const watchdog = setInterval(() => {
    if (!closed && !timer && Date.now() - lastMsg > STALL_MS) reconnectLater()
  }, 2000)
  connect()
  return () => {
    closed = true
    es?.close()
    clearInterval(watchdog)
    if (timer) clearTimeout(timer)
  }
}
