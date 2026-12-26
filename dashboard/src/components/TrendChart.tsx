import { useEffect, useMemo, useState } from 'react'
import { Line } from 'react-chartjs-2'
import {
  CategoryScale, Chart as ChartJS, Filler, Legend, LinearScale,
  LineElement, PointElement, Tooltip,
} from 'chart.js'
import { api } from '../lib/api'
import type { TrendPoint } from '../lib/types'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Filler, Tooltip, Legend)

function cssToken(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

function withAlpha(color: string, alpha: number): string {
  const hex = color.replace('#', '')
  if (!/^[0-9a-fA-F]{6}$/.test(hex)) return color
  const red = parseInt(hex.slice(0, 2), 16)
  const green = parseInt(hex.slice(2, 4), 16)
  const blue = parseInt(hex.slice(4, 6), 16)
  return `rgba(${red},${green},${blue},${alpha})`
}

export function TrendChart({ source }: { source: string }) {
  const [hours, setHours] = useState(24)
  const [points, setPoints] = useState<TrendPoint[]>([])
  const [error, setError] = useState(false)

  useEffect(() => {
    setError(false)
    api.trend(hours, source).then(setPoints).catch(() => setError(true))
  }, [hours, source])

  const palette = useMemo(() => ({
    canvas: cssToken('--canvas'),
    panel: cssToken('--panel'),
    border: cssToken('--border'),
    telemetry: cssToken('--telemetry'),
    text: cssToken('--text'),
    accent: cssToken('--accent'),
  }), [])

  const data = useMemo(() => ({
    labels: points.map((point) => new Date(point.bucket).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })),
    datasets: [{
      label: 'Available bikes',
      data: points.map((point) => point.bikes_total),
      borderColor: palette.telemetry,
      backgroundColor: withAlpha(palette.telemetry, 0.2),
      borderWidth: 2,
      tension: 0.3,
      fill: true,
      pointRadius: points.length <= 2 ? 4 : 2.5,
      pointBackgroundColor: palette.telemetry,
      pointHoverRadius: 5,
      pointHoverBackgroundColor: palette.accent,
      pointHoverBorderColor: palette.text,
      pointHoverBorderWidth: 2,
    }],
  }), [points, palette])

  const tickIndexes = useMemo(() => {
    const indexes = new Set<number>()
    if (!data.labels.length) return indexes
    const step = Math.max(1, Math.ceil(data.labels.length / 5))
    for (let index = 0; index < data.labels.length; index += step) indexes.add(index)
    indexes.add(data.labels.length - 1)
    return indexes
  }, [data.labels])

  const handlePreset = (h: number) => {
    setHours(h)
  }

  const presetButtons = [1, 6, 12, 24]

  return (
    <section className="panel trend-panel" aria-label="Available bikes trend">
      <header className="panel-header">
        <h2>Available bikes trend</h2>
        <output>{hours}h</output>
        <div className="preset-buttons">
          {presetButtons.map((h) => (
            <button
              key={h}
              className={`preset-btn${hours === h ? ' preset-active' : ''}`}
              onClick={() => handlePreset(h)}
              aria-label={`Show ${h} hour trend`}
            >
              {h}h
            </button>
          ))}
        </div>
      </header>
      <div className="range-row">
        <input
          aria-label="Trend range hours"
          type="range"
          min="1"
          max="24"
          value={hours}
          onChange={(event) => setHours(Number(event.target.value))}
          className="thin-slider"
        />
        <span className="slider-ticks" aria-hidden="true">
          {[1, 6, 12, 18, 24].map((h) => <span key={h} className="tick-label">{h}h</span>)}
        </span>
      </div>
      {error ? (
        <div className="empty-state">ERR / Trend unavailable</div>
      ) : points.length ? (
        <div className="trend-canvas">
        <Line data={data} options={{
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              enabled: true,
              mode: 'index' as const,
              intersect: false,
              backgroundColor: palette.panel,
              titleColor: palette.telemetry,
              bodyColor: palette.text,
              borderColor: palette.telemetry,
              borderWidth: 1,
              padding: 8,
              displayColors: true,
              callbacks: {
                label: (context) => {
                  const label = context.label || 'Data'
                  const value = context.parsed.y || 0
                  return `${label}: ${value}`
                },
              },
            },
          },
          scales: {
            x: {
              ticks: {
                color: palette.text,
                font: { family: 'JetBrains Mono' },
                autoSkip: false,
                callback: (_value, index) => tickIndexes.has(index) ? data.labels[index] : '',
              },
              grid: { color: withAlpha(palette.border, 0.38) },
            },
            y: {
              ticks: {
                color: palette.text,
                font: { family: 'JetBrains Mono' },
                callback: (value) => `${value}`,
              },
              grid: { color: withAlpha(palette.border, 0.38) },
            },
          },
        }} />
        </div>
      ) : <div className="empty-state">Collecting data...</div>}
    </section>
  )
}