import { useState } from 'react'

function defaultDeparture() {
  const d = new Date(Date.now() + 60 * 60 * 1000)
  d.setMinutes(0, 0, 0)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`
}

export default function TripForm({ onSubmit, loading }) {
  const [form, setForm] = useState({
    origin: 'Chicago, IL',
    destination: 'Denver, CO',
    departure: defaultDeparture(),
    load_lb: 38000,
    interval_miles: 25,
  })
  const set = key => e => setForm(f => ({ ...f, [key]: e.target.value }))

  const submit = e => {
    e.preventDefault()
    onSubmit({
      ...form,
      departure: new Date(form.departure).toISOString(),   // local time -> UTC
      load_lb: Number(form.load_lb),
      interval_miles: Number(form.interval_miles),
    })
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <label>Origin<input value={form.origin} onChange={set('origin')} placeholder="City, ST" required /></label>
      <label>Destination<input value={form.destination} onChange={set('destination')} placeholder="City, ST" required /></label>
      <div className="row">
        <label>Departure<input type="datetime-local" value={form.departure} onChange={set('departure')} required /></label>
      </div>
      <div className="row">
        <label>Load (lb)<input type="number" min="500" max="80000" step="500" value={form.load_lb} onChange={set('load_lb')} required /></label>
        <label>Checkpoints every
          <select value={form.interval_miles} onChange={set('interval_miles')}>
            <option value="10">10 miles</option>
            <option value="25">25 miles</option>
            <option value="50">50 miles</option>
          </select>
        </label>
      </div>
      <button type="submit" disabled={loading}>{loading ? 'Checking routes and weather…' : 'Find safest route'}</button>
    </form>
  )
}
