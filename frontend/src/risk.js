// Shared risk colours and formatting helpers.

export const LEVELS = ['Low', 'Moderate', 'High', 'Severe', 'No Travel']
export const LEVEL_COLORS = ['#2e9e5b', '#e6b800', '#f07c22', '#d32f2f', '#6a1b9a']
export const ROUTE_COLORS = ['#1f6feb', '#8b5cf6', '#0ea5a4']
export const ROUTE_NAMES = ['A', 'B', 'C']

export function fmtTime(iso) {
  return new Date(iso).toLocaleString([], {
    weekday: 'short', hour: '2-digit', minute: '2-digit',
  })
}

export function fmtHours(h) {
  const hh = Math.floor(h)
  const mm = Math.round((h - hh) * 60)
  return `${hh}h ${String(mm).padStart(2, '0')}m`
}
