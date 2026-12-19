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
      <header className="panel-header">
        <h2>Station status</h2>
        <div className="json-toggle" role="group" aria-label="View mode">
          <button type="button" className="json-btn" onClick={() => setJsonMode(false)} aria-pressed={!jsonMode}>TABLE</button>
          <button type="button" className="json-btn" onClick={() => setJsonMode(true)} aria-pressed={jsonMode}>JSON</button>
        </div>
      </header>
      {jsonMode ? <pre className="json-view">{JSON.stringify(sorted, null, 2)}</pre> : (
        <div className="table-wrap">
          <table className="station-table">
            <colgroup>
              <col className="station-column" />
              <col className="source-column" />
              <col className="bikes-column" />
              <col className="status-column" />
              <col className="dock-column" />
              <col className="update-column" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col"><button onClick={() => sortBy('station_name')}>Station</button></th>
                <th scope="col"><button onClick={() => sortBy('source')}>Source</button></th>
                <th scope="col" className="numeric"><button onClick={() => sortBy('bikes_available')}>Bikes</button></th>
                <th scope="col"><button onClick={() => sortBy('status_label')}>Status</button></th>
                <th scope="col" className="dock-cell">Dock bar</th>
                <th scope="col" className="numeric update-cell"><button onClick={() => sortBy('observed_at')}>Update</button></th>
              </tr>
            </thead>
            <tbody>{sorted.map((station) => {
              const key = `${station.source}:${station.station_id}`
              const code = statusCode(station.status_label)
              const total = Math.max(station.bikes_available + station.docks_available, 1)
              const filled = Math.round(10 * station.bikes_available / total)
              const statusClass = code === 'OK' ? 'status-code' : code === 'EMPTY' || code === 'FULL' ? 'status-code-alert' : code === 'LOW' || code === 'NEAR FULL' ? 'status-code-low' : code === 'OFFLINE' ? 'status-code-offline' : 'status-code'
              return (
                <tr key={key} className={selectedKey === key ? 'selected' : ''} onClick={() => onSelect(station)}>
                  <td className="station-cell"><strong>{station.station_name ?? station.station_id}</strong><small>{station.station_id}</small></td>
                  <td className="source-cell">{station.source}</td>
                  <td className="numeric">{formatCount(station.bikes_available)}</td>
                  <td className="status-cell"><span className={statusClass}>{code}</span></td>
                  <td className="dock-cell">
                    <div className="dock-bar" aria-label={`${station.bikes_available} bikes, ${station.docks_available} free docks`}>
                      {Array.from({ length: 10 }, (_, index) => <span key={index} className={index < filled ? 'cell filled' : 'cell empty'} />)}
                    </div>
                  </td>
                  <td className="numeric update-cell">{formatAge(station.observed_at)}</td>
                </tr>
              )
            })}</tbody>
          </table>
        </div>
      )}
    </section>
  )
}