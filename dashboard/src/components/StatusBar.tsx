import { formatLatency } from '../lib/format'
import type { ConnectionState, Health } from '../lib/types'

const GRAFANA_URL = import.meta.env.VITE_GRAFANA_URL || 'http://127.0.0.1:3000'

export function StatusBar({ state, health, latencySeconds }: { state: ConnectionState; health: Health | null; latencySeconds: number | null }) {
  return (
    <footer className="status-bar">
      <span>v1.0</span><span>{health?.environment ?? 'PROD'}</span><span>STATE {state}</span>
      <span>latency {formatLatency(latencySeconds)}</span>
      <span>rate {health?.citybikes_remaining_limit ?? 'UNAVAILABLE'}</span>
      <a href={GRAFANA_URL} target="_blank" rel="noreferrer">System health</a>
      <span>No personal data collected</span><a href="/terms">Terms</a>
    </footer>
  )
}
