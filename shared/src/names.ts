// Display names for the technical IDs used across the pipeline (HW_SLOW, TRUCK_001, JOB_9921 ...).
// The IDs are join keys in the simulator, matcher, scorer, routing, topics and tests, so they are never renamed.
// The apps only show friendlier names; the raw ID is kept in a hover tooltip (see `idTitle`).
// A real deployment would take these names from reference data (segment names, fleet numbers, customers) instead.

const SEGMENT_NAMES: Record<string, string> = {
  HW_APPROACH: 'Highway approach',
  HW_SLOW: 'Slow highway stretch',
  HW_RECOVERY: 'Highway recovery',
}

const title = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).toLowerCase()

/** Fallback for ids with no entry above: "CITY_B" -> "City road B", "DETOUR_2" -> "Detour 2". */
function prettifySegment(id: string): string {
  const [head, ...rest] = id.split('_')
  const tail = rest.join(' ')
  const base = { HW: 'Highway', CITY: 'City road', DETOUR: 'Detour' }[head] ?? title(head)
  return tail ? `${base} ${tail}` : base
}

export const segmentName = (id: string): string => SEGMENT_NAMES[id] ?? prettifySegment(id)

const SEGMENT_SHORT: Record<string, string> = { HW_APPROACH: 'Approach', HW_SLOW: 'Slow stretch', HW_RECOVERY: 'Recovery' }

/** Shorter name for tight spaces such as map labels. */
export const segmentShortName = (id: string): string => SEGMENT_SHORT[id] ?? segmentName(id).replace('City road', 'City')

/** "GF_HW_SLOW" is the hazard zone over HW_SLOW. */
const lowerFirst = (s: string) => s.charAt(0).toLowerCase() + s.slice(1)
export const hazardName = (id: string): string => (id.startsWith('GF_') ? `Hazard on ${lowerFirst(segmentName(id.slice(3)))}` : `Hazard ${id}`)

const asNumber = (digits: string) => String(Number(digits))

/** "TRUCK_001" -> "Truck 1", "VAN_011" -> "Van 11". */
export function vehicleName(id: string): string {
  const m = /^([A-Z]+)_(\d+)$/.exec(id)
  return m ? `${title(m[1])} ${asNumber(m[2])}` : id
}

/** "JOB_9921" -> "Delivery 9921". */
export function jobName(id: string): string {
  const m = /^JOB_(\d+)$/.exec(id)
  return m ? `Delivery ${m[1]}` : id
}

/** "R_B" -> "Route B". */
export function routeName(id: string): string {
  const m = /^R_(.+)$/.exec(id)
  return m ? `Route ${m[1]}` : id
}

/** "DRV_318" -> "Driver 318". */
export function driverName(id: string): string {
  const m = /^DRV_(\d+)$/.exec(id)
  return m ? `Driver ${m[1]}` : id
}

/** The friendly name for any known id; unknown ids come back unchanged, never guessed. */
export function nameOf(id: string): string {
  const prefix = id.split('_')[0]
  switch (prefix) {
    case 'HW': case 'CITY': case 'DETOUR': return segmentName(id)
    case 'GF': return hazardName(id)
    case 'JOB': return jobName(id)
    case 'R': return routeName(id)
    case 'DRV': return driverName(id)
    case 'TRUCK': case 'VAN': return vehicleName(id)
    default: return id
  }
}

const ID_IN_TEXT = /\b(?:GF_[A-Z0-9_]+|HW_[A-Z_]+|CITY_[A-Z0-9]+|DETOUR_\d+|JOB_\d+|TRUCK_\d+|VAN_\d+|DRV_\d+|R_[A-Z0-9]+)\b/g

/** Replaces known ids inside sentences the server builds ("JOB_9921 will miss its window"). Other text is untouched. */
export const humanize = (text: string | null | undefined): string => (text ?? '').replace(ID_IN_TEXT, nameOf)

/** Tooltip text that keeps the technical id findable, e.g. for support: title={idTitle('HW_SLOW')}. */
export const idTitle = (id: string): string => `ID: ${id}`
