import { LEVELS, LEVEL_COLORS, ROUTE_COLORS, ROUTE_NAMES, fmtHours, fmtTime } from '../risk.js'

function RiskBar({ milesByRisk, total }) {
  return (
    <div className="riskbar" title={LEVELS.map(l => `${l}: ${milesByRisk[l]} mi`).join('\n')}>
      {LEVELS.map((l, i) => milesByRisk[l] > 0 && (
        <span key={l} style={{ width: `${(100 * milesByRisk[l]) / total}%`, background: LEVEL_COLORS[i] }} />
      ))}
    </div>
  )
}

export default function RouteCards({ plan, selected, onSelect }) {
  return (
    <div className="cards">
      <div className="reason"><b>Recommended: Route {ROUTE_NAMES[plan.recommended_route]}.</b> {plan.recommendation_reason}</div>
      {[...plan.routes].sort((a, b) => a.rank - b.rank).map(r => {
        const total = Object.values(r.miles_by_risk).reduce((a, b) => a + b, 0) || 1
        return (
          <button key={r.id} className={`card ${r.id === selected ? 'active' : ''}`} onClick={() => onSelect(r.id)}
            style={{ borderLeftColor: ROUTE_COLORS[r.id] }}>
            <div className="card-head">
              <span>Route {ROUTE_NAMES[r.id]}</span>
              {r.recommended && <span className="badge">Recommended</span>}
              <span className="rank">#{r.rank}</span>
            </div>
            <div className="card-stats">
              <span>{r.distance_miles} mi</span>
              <span>{fmtHours(r.duration_hours)}</span>
              <span>arrive {fmtTime(r.arrival)}</span>
            </div>
            <RiskBar milesByRisk={r.miles_by_risk} total={total} />
            <div className="card-risk">
              <span>Severe {r.miles_by_risk.Severe} mi</span>
              <span>High {r.miles_by_risk.High} mi</span>
              <span>Avg risk {r.average_risk.toFixed(2)}</span>
              <span>Worst <b style={{ color: LEVEL_COLORS[LEVELS.indexOf(r.worst_risk)] }}>{r.worst_risk}</b></span>
              {r.miles_by_risk['No Travel'] > 0 && <span className="danger">No Travel {r.miles_by_risk['No Travel']} mi</span>}
            </div>
          </button>
        )
      })}
    </div>
  )
}
