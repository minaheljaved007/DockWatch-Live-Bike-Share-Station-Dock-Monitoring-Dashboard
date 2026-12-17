import { formatAge, formatCount } from '../lib/format'
import type { Summary } from '../lib/types'

export function MetricStrip({ summary }: { summary: Summary | null }) {
  return (
    <section className="metric-strip" aria-label="DockWatch metrics">
      <div><span>Bikes available</span><strong>{formatCount(summary?.bikes_available)}</strong></div>
      <div><span>Dock alerts</span><strong>{formatCount(summary?.alert_count)}</strong></div>
      <div><span>Last update</span><strong>{formatAge(summary?.last_update ?? null)}</strong></div>
    </section>
  )
}
