import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import { HeatLayer as LeafletHeat } from 'leaflet.heat'

// Gradient stops line up with the risk table: intensity = worst of wind/55, rain/1.0, snow/3.0,
// so 25 mph (Moderate) ~0.45, 35 mph (High) ~0.64, 45 mph (Severe) ~0.82, 55 mph (No Travel) = 1.
const GRADIENT = { 0.25: '#2e9e5b', 0.45: '#e6b800', 0.64: '#f07c22', 0.82: '#d32f2f', 1.0: '#6a1b9a' }

/**
 * One heat layer for the whole session. Moving the slider only swaps the
 * intensity values (setLatLngs), so it stays smooth: no network, no re-mount.
 */
export default function HeatLayer({ points, values, visible }) {
  const map = useMap()
  const layerRef = useRef(null)

  useEffect(() => {
    layerRef.current = new LeafletHeat([], {
      radius: 38, blur: 30, maxZoom: 9, max: 1.0, minOpacity: 0.15, gradient: GRADIENT,
    })
    return () => {
      if (map.hasLayer(layerRef.current)) map.removeLayer(layerRef.current)
      layerRef.current = null
    }
  }, [map])

  useEffect(() => {
    const layer = layerRef.current
    if (!layer) return
    if (!visible || !points?.length || !values) {
      if (map.hasLayer(layer)) map.removeLayer(layer)
      return
    }
    layer.setLatLngs(points.map(([lat, lon], i) => [lat, lon, values[i]]))
    if (!map.hasLayer(layer)) layer.addTo(map)
  }, [map, points, values, visible])

  return null
}
