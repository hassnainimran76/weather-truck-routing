import { useMemo, useState } from 'react'
import TripForm from './components/TripForm.jsx'
import MapView from './components/MapView.jsx'
import RouteCards from './components/RouteCards.jsx'
import HeatSlider from './components/HeatSlider.jsx'
import './App.css'

export default function App() {
  const [plan, setPlan] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(0)
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [showHeat, setShowHeat] = useState(true)

  const submit = async body => {
    setLoading(true)
    setError('')
    setPlaying(false)
    try {
      const res = await fetch('/api/plan/', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`)
      setPlan(data)
      setSelected(data.recommended_route)
      setHour(0)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const heatValues = useMemo(() => plan?.heatmap.intensity[hour], [plan, hour])

  return (
    <div className="layout">
      <aside className="side">
        <h1>Weather-Aware Truck Routing</h1>
        <p className="sub">Three route options, weather at each checkpoint's ETA, and the safest pick for your load.</p>
        <TripForm onSubmit={submit} loading={loading} />
        {error && <div className="error">{error}</div>}
        {plan && (
          <>
            <HeatSlider start={plan.heatmap.start} hours={plan.heatmap.intensity.length} hour={hour} setHour={setHour}
              playing={playing} setPlaying={setPlaying} show={showHeat} setShow={setShowHeat} />
            <RouteCards plan={plan} selected={selected} onSelect={setSelected} />
            <ul className="notes">{plan.notes.map(n => <li key={n}>{n}</li>)}</ul>
          </>
        )}
      </aside>
      <main className="map-wrap">
        <MapView plan={plan} selected={selected} onSelect={setSelected} heatValues={heatValues} showHeat={showHeat} />
        {loading && <div className="overlay">Checking 3 routes and the forecast along each…</div>}
      </main>
    </div>
  )
}
