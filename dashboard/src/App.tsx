import { useEffect, useMemo, useState } from 'react'
import { api } from './lib/api'
import { useLiveStations } from './lib/useLiveStations'
import { formatAge } from './lib/format'
import type { Health, Station, Summary } from './lib/types'
import { MetricStrip } from './components/MetricStrip'
import { TrendChart } from './components/TrendChart'
import { Filters } from './components/Filters'
import { StationTable } from './components/StationTable'
import { StationInspector } from './components/StationInspector'
import { StatusBar } from './components/StatusBar'
import { Skeleton } from './components/Skeleton'
import Terms from './Terms'

export default function App() {
  if (window.location.pathname === '/terms') return <Terms />
  return <Dashboard />
}

function Dashboard() {
  const { stations, connectionState, lastMessageAt } = useLiveStations()
  const [summary, setSummary] = useState<Summary | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [summaryError, setSummaryError] = useState(false)
  const [search, setSearch] = useState('')
  const [source, setSource] = useState('')
  const [status, setStatus] = useState('')
  const [selected, setSelected] = useState<Station | null>(null)

  useEffect(() => {
    const refresh = () => {
      setSummaryError(false)
      Promise.all([api.summary(), api.health()]).then(([nextSummary, nextHealth]) => {
        setSummary(nextSummary); setHealth(nextHealth)
      }).catch(() => setSummaryError(true))
    }
    refresh()
    const timer = window.setInterval(refresh, 15000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    if (selected) {
      const next = stations.find((station) => `${station.source}:${station.station_id}` === `${selected.source}:${selected.station_id}`)
      if (next) setSelected(next)
    }
  }, [stations])

  const sources = useMemo(() => [...new Set(stations.map((station) => station.source))].sort(), [stations])
  const statuses = useMemo(() => [...new Set(stations.map((station) => station.status_label))].sort(), [stations])

  const filtered = useMemo(() => stations.filter((station) => {
    const term = search.trim().toLowerCase()
    const matchesSearch = !term || station.station_name?.toLowerCase().includes(term) || station.station_id.toLowerCase().includes(term)
    return matchesSearch && (!source || station.source === source) && (!status || station.status_label === status)
  }), [stations, search, source, status])

  const selectedKey = selected ? `${selected.source}:${selected.station_id}` : null

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="topbar">
          <strong>DOCKWATCH</strong>
          <span className="live-code">{connectionState}</span>
          <span className={`live-dot ${connectionState === 'LIVE' ? 'is-live' : 'is-idle'}`} aria-label={connectionState === 'LIVE' ? 'Live connection' : 'Connection not live'} />
          <time>
            {lastMessageAt ? new Date(lastMessageAt).toLocaleTimeString(undefined, { timeZoneName: 'short' }) : 'UNAVAILABLE'}
            <span className="updated-ago">{lastMessageAt ? `updated ${formatAge(new Date(lastMessageAt).toISOString())}` : 'updated UNAVAILABLE'}</span>
          </time>
        </div>
        <section className="swiss-index">
          <span>01 TREND</span>
          <span>02 INSPECTOR</span>
          <span>03 STATIONS</span>
        </section>
      </header>
      <main>
        {summaryError ? <div className="error-banner">ERR / REST unavailable. Live snapshot will retry through reconnect.</div> : null}
        {connectionState === 'CONNECTING' || connectionState === 'LOADING SNAPSHOT' ? <Skeleton stage={connectionState} /> : null}
        <MetricStrip summary={summary} stations={stations} onStatus={(label) => setStatus(label === 'OK' ? 'Balanced' : label === 'EMPTY' ? 'Empty Alert' : label === 'FULL' ? 'Full Dock Alert' : label === 'LOW' ? 'Low Bikes' : label === 'NEAR FULL' ? 'Nearly Full' : 'OFFLINE')} />
        <div className="workspace-grid">
          <div className="left-pane"><TrendChart source={source} /><StationInspector station={selected} /></div>
          <div className="right-pane">
            <Filters search={search} source={source} status={status} sources={sources} statuses={statuses} onSearch={setSearch} onSource={setSource} onStatus={setStatus} onReset={() => { setSearch(''); setSource(''); setStatus('') }} />
            {filtered.length ? <StationTable stations={filtered} selectedKey={selectedKey} onSelect={setSelected} /> : <section className="panel table-panel"><header className="panel-header"><h2>Station status</h2></header><div className="empty-state">EMPTY / No stations match filters</div></section>}
          </div>
        </div>
      </main>
      <StatusBar state={connectionState} health={health} latencySeconds={summary?.latest_batch_latency_seconds ?? null} />
    </div>
  )
}
