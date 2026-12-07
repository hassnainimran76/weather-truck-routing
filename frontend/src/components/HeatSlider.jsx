import { useEffect } from 'react'
import { LEVELS, LEVEL_COLORS } from '../risk.js'

export default function HeatSlider({ start, hours, hour, setHour, playing, setPlaying, show, setShow }) {
  useEffect(() => {
    if (!playing) return
    const id = setInterval(() => setHour(h => (h >= hours - 1 ? 0 : h + 1)), 450)
    return () => clearInterval(id)
  }, [playing, hours, setHour])

  const at = new Date(new Date(start).getTime() + hour * 3600 * 1000)
  return (
    <div className="heat">
      <div className="heat-top">
        <label className="toggle"><input type="checkbox" checked={show} onChange={e => setShow(e.target.checked)} /> Weather heatmap</label>
        <button type="button" className="play" onClick={() => setPlaying(p => !p)} disabled={!show}>
          {playing ? 'Pause' : 'Play'}
        </button>
        <span className="heat-time">+{hour} h · {at.toLocaleString([], { weekday: 'short', hour: '2-digit', minute: '2-digit' })}</span>
      </div>
      <input type="range" min="0" max={hours - 1} value={hour} disabled={!show}
        onChange={e => { setPlaying(false); setHour(Number(e.target.value)) }} />
      <div className="legend">
        {LEVELS.map((l, i) => <span key={l}><i style={{ background: LEVEL_COLORS[i] }} />{l}</span>)}
      </div>
    </div>
  )
}
