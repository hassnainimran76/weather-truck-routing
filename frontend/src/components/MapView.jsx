import { useEffect, useMemo } from 'react'
import { CircleMarker, MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'
import L from 'leaflet'
import markerIcon from 'leaflet/dist/images/marker-icon.png'
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png'
import markerShadow from 'leaflet/dist/images/marker-shadow.png'
import HeatLayer from './HeatLayer.jsx'
import { LEVEL_COLORS, ROUTE_COLORS, ROUTE_NAMES, fmtTime } from '../risk.js'

const pin = L.icon({ iconUrl: markerIcon, iconRetinaUrl: markerIcon2x, shadowUrl: markerShadow,
  iconSize: [25, 41], iconAnchor: [12, 41], tooltipAnchor: [12, -28] })

function FitTo({ bounds }) {
  const map = useMap()
  useEffect(() => {
    if (bounds) map.fitBounds(bounds, { padding: [40, 40] })
  }, [map, bounds])
  return null
}

export default function MapView({ plan, selected, onSelect, heatValues, showHeat }) {
  const lines = useMemo(() => plan?.routes.map(r => r.geometry.map(([lon, lat]) => [lat, lon])) ?? [], [plan])
  const bounds = useMemo(() => {
    if (!plan) return null
    const r = plan.routes.find(x => x.id === selected) ?? plan.routes[0]
    return L.latLngBounds(r.geometry.map(([lon, lat]) => [lat, lon]))
  }, [plan, selected])

  return (
    <MapContainer center={[39.5, -98.35]} zoom={4} preferCanvas className="map">
      <TileLayer
        url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
        attribution="Tiles &copy; Esri" maxZoom={18}
      />
      {plan && (
        <>
          <HeatLayer points={plan.heatmap.points} values={heatValues} visible={showHeat} />
          {/* draw unselected routes first so the selected one sits on top */}
          {[...plan.routes].sort((a, b) => (a.id === selected) - (b.id === selected)).map(r => (
            <Polyline key={r.id} positions={lines[r.id]} eventHandlers={{ click: () => onSelect(r.id) }}
              pathOptions={{ color: ROUTE_COLORS[r.id], weight: r.id === selected ? 7 : 4,
                opacity: r.id === selected ? 0.95 : 0.45 }}>
              <Tooltip sticky>Route {ROUTE_NAMES[r.id]}{r.recommended ? ' (recommended)' : ''}</Tooltip>
            </Polyline>
          ))}
          {plan.routes.map(r => r.checkpoints.map((c, i) => {
            const active = r.id === selected
            return (
              <CircleMarker key={`${r.id}-${i}`} center={[c.lat, c.lon]} radius={active ? 6 : 3}
                pathOptions={{ color: '#fff', weight: active ? 1.5 : 0.5, fillColor: LEVEL_COLORS[c.level],
                  fillOpacity: active ? 0.95 : 0.5 }}
                eventHandlers={{ click: () => onSelect(r.id) }}>
                {active && (
                  <Tooltip>
                    <b>Route {ROUTE_NAMES[r.id]} · mile {Math.round(c.mile)}</b><br />
                    ETA {fmtTime(c.eta)}<br />
                    Risk: <b style={{ color: LEVEL_COLORS[c.level] }}>{c.risk}</b>{c.driver ? ` (${c.driver})` : ''}<br />
                    Wind {c.wind_mph} mph (gust {c.gust_mph})<br />
                    Rain {c.rain_in_hr} in/hr · Snow {c.snow_in_hr} in/hr
                  </Tooltip>
                )}
              </CircleMarker>
            )
          }))}
          <Marker position={[plan.origin.lat, plan.origin.lon]} icon={pin}>
            <Tooltip>Origin: {plan.origin.label}</Tooltip>
          </Marker>
          <Marker position={[plan.destination.lat, plan.destination.lon]} icon={pin}>
            <Tooltip>Destination: {plan.destination.label}</Tooltip>
          </Marker>
          <FitTo bounds={bounds} />
        </>
      )}
    </MapContainer>
  )
}
