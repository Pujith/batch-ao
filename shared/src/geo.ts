// Tile-free projection: lat/lon -> local SVG coordinates. No basemap, no external map service.
export type LatLon = [number, number]

export interface Projector {
  x: (lon: number) => number
  y: (lat: number) => number
  path: (poly: LatLon[]) => string
  width: number
  height: number
}

export function makeProjector(polys: LatLon[][], width: number, height: number, pad = 48): Projector {
  const all = polys.flat()
  const lats = all.map((p) => p[0])
  const lons = all.map((p) => p[1])
  const minLat = Math.min(...lats), maxLat = Math.max(...lats)
  const minLon = Math.min(...lons), maxLon = Math.max(...lons)
  const cosLat = Math.cos(((minLat + maxLat) / 2) * (Math.PI / 180))
  const spanX = Math.max((maxLon - minLon) * cosLat, 1e-6)
  const spanY = Math.max(maxLat - minLat, 1e-6)
  const scale = Math.min((width - pad * 2) / spanX, (height - pad * 2) / spanY)
  const offX = (width - spanX * scale) / 2
  const offY = (height - spanY * scale) / 2
  const x = (lon: number) => offX + (lon - minLon) * cosLat * scale
  const y = (lat: number) => height - (offY + (lat - minLat) * scale)
  const path = (poly: LatLon[]) => poly.map((p, i) => `${i ? 'L' : 'M'}${x(p[1]).toFixed(1)} ${y(p[0]).toFixed(1)}`).join(' ')
  return { x, y, path, width, height }
}
