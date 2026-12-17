import type { ConnectionState, Health } from '../lib/types'

export function StatusBar({ state, health, latencySeconds }: { state: ConnectionState; health: Health | null; latencySeconds: number | null }) {
  return (
    <footer className="status-bar">
      <span>v1.0</span><span>{health?.environment ?? 'PROD'}</span><span>STATE {state}</span>
      <span>latency {latencySeconds == null ? 'UNAVAILABLE' : `${Math.round(latencySeconds)}s`}</span>
      <span>rate {health?.citybikes_remaining_limit ?? 'UNAVAILABLE'}</span>
      <span>No personal data collected</span><a href="/terms">Terms</a>
    </footer>
  )
}
