import { useEffect, useMemo, useState } from 'react'
import { Line } from 'react-chartjs-2'
import {
  CategoryScale, Chart as ChartJS, Filler, Legend, LinearScale,
  LineElement, PointElement, Tooltip,
} from 'chart.js'
import { api } from '../lib/api'
import type { TrendPoint } from '../lib/types'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Filler, Tooltip, Legend)

export function TrendChart({ source }: { source: string }) {
  const [hours, setHours] = useState(24)
  const [points, setPoints] = useState<TrendPoint[]>([])
  const [error, setError] = useState(false)

  useEffect(() => {
    setError(false)
    api.trend(hours, source).then(setPoints).catch(() => setError(true))
  }, [hours, source])

  const data = useMemo(() => ({
    labels: points.map((point) => new Date(point.bucket).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })),
    datasets: [{
      label: 'Available bikes', data: points.map((point) => point.bikes_total),
      borderColor: '#5BC0DE', backgroundColor: '#1C2541', borderWidth: 2, tension: 0,
      pointRadius: 0,
    }],
  }), [points])

  return (
    <section className="panel trend-panel" aria-label="Available bikes trend">
      <header className="panel-header"><h2>Available bikes trend</h2><output>{hours}h</output></header>
      <div className="range-row"><input aria-label="Trend range hours" type="range" min="1" max="24" value={hours} onChange={(event) => setHours(Number(event.target.value))} /></div>
      {error ? <div className="empty-state">ERR / Trend unavailable</div> : points.length ? (
        <Line data={data} options={{ responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { ticks: { color: '#F4D6B0', font: { family: 'JetBrains Mono' } }, grid: { color: '#3A506B' } }, y: { ticks: { color: '#F4D6B0', font: { family: 'JetBrains Mono' } }, grid: { color: '#3A506B' } } } }} />
      ) : <div className="empty-state">LOADING TREND / No points in range</div>}
    </section>
  )
}
