import { formatAge, formatCount, statusCode } from '../lib/format'
import type { Station, Summary } from '../lib/types'

const STATUS_LABELS = ['EMPTY', 'LOW', 'OK', 'NEAR FULL', 'FULL', 'OFFLINE'] as const
type StatusLabel = typeof STATUS_LABELS[number]

interface Props {
  summary: Summary | null
  stations: Station[]
  onStatus?: (label: StatusLabel) => void
}

export function MetricStrip({ summary, stations, onStatus }: Props) {
  const counts = STATUS_LABELS.reduce<Record<StatusLabel, number>>((totals, label) => {
    totals[label] = stations.filter((station) => statusCode(station.status_label) === label).length
    return totals
  }, { EMPTY: 0, LOW: 0, OK: 0, 'NEAR FULL': 0, FULL: 0, OFFLINE: 0 })
  const alertCount = counts.EMPTY + counts.FULL

  return (
    <section className="metric-strip" aria-label="DockWatch metrics">
      <div className="metric-item"><span>Bikes available</span><strong>{formatCount(summary?.bikes_available)}</strong></div>
      <div className="metric-item">
        <span>Dock alerts</span>
        <strong>{formatCount(alertCount)}</strong>
        <span className="alert-breakdown">FULL {counts.FULL} / EMPTY {counts.EMPTY}</span>
      </div>
      <div className="metric-item"><span>Last update</span><strong>{formatAge(summary?.last_update ?? null)}</strong></div>
      <div className="fleet-distribution" aria-label="Fleet distribution status">
        <div className="fleet-bar" role="group" aria-label="Filter stations by status">
          {STATUS_LABELS.map((label) => (
            <button
              key={label}
              type="button"
              className={`fleet-segment fleet-${label.toLowerCase().replace(' ', '-')}`}
              aria-label={`${label}: ${counts[label]} stations`}
              title={`${label}: ${counts[label]}`}
              onClick={() => onStatus?.(label)}
              style={{ flexGrow: counts[label] }}
            />
          ))}
        </div>
        <div className="fleet-legend" aria-hidden="true">
          {STATUS_LABELS.map((label) => <span key={label}>{label}: {counts[label]}</span>)}
        </div>
      </div>
    </section>
  )
}