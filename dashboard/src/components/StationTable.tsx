import { useMemo, useState } from 'react'
import { formatAge, formatCount, statusCode } from '../lib/format'
import type { Station } from '../lib/types'

interface Props { stations: Station[]; selectedKey: string | null; onSelect: (station: Station) => void }

type SortKey = 'station_name' | 'source' | 'status_label' | 'bikes_available' | 'observed_at'

export function StationTable({ stations, selectedKey, onSelect }: Props) {
  const [sortKey, setSortKey] = useState<SortKey>('station_name')
  const [ascending, setAscending] = useState(true)
  const [jsonMode, setJsonMode] = useState(false)

  const sorted = useMemo(() => [...stations].sort((left, right) => {
    const a = left[sortKey]
    const b = right[sortKey]
    const comparison = typeof a === 'number' && typeof b === 'number'
      ? a - b
      : String(a ?? '').localeCompare(String(b ?? ''), undefined, { numeric: true })
    return ascending ? comparison : -comparison
  }), [stations, sortKey, ascending])

  const sortBy = (key: SortKey) => {
    if (key === sortKey) setAscending((value) => !value)
    else { setSortKey(key); setAscending(true) }
  }

  return (
    <section className="panel table-panel" aria-label="Station status list">
      <header className="panel-header"><h2>Station status</h2><button type="button" onClick={() => setJsonMode((value) => !value)}>{jsonMode ? 'TABLE' : 'JSON'}</button></header>
      {jsonMode ? <pre className="json-view">{JSON.stringify(sorted, null, 2)}</pre> : (
        <div className="table-wrap"><table>
          <thead><tr><th><button onClick={() => sortBy('station_name')}>Station</button></th><th><button onClick={() => sortBy('source')}>Source</button></th><th><button onClick={() => sortBy('bikes_available')}>Bikes</button></th><th><button onClick={() => sortBy('status_label')}>Status</button></th><th><button onClick={() => sortBy('observed_at')}>Update</button></th></tr></thead>
          <tbody>{sorted.map((station) => {
            const key = `${station.source}:${station.station_id}`
            const code = statusCode(station.status_label)
            return <tr key={key} className={selectedKey === key ? 'selected' : ''} onClick={() => onSelect(station)}><td><strong>{station.station_name ?? station.station_id}</strong><small>{station.station_id}</small></td><td>{station.source}</td><td className="numeric">{formatCount(station.bikes_available)}</td><td><span className={code === 'OK' ? 'status-code' : 'status-code alert'}>{code}</span></td><td className="numeric">{formatAge(station.observed_at)}</td></tr>
          })}</tbody>
        </table></div>
      )}
    </section>
  )
}
