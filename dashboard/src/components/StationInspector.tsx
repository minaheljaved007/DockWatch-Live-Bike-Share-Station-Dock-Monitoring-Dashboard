import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { formatLocal, statusCode } from '../lib/format'
import type { Station, StationDetail } from '../lib/types'

export function StationInspector({ station }: { station: Station | null }) {
  const [detail, setDetail] = useState<StationDetail | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    setDetail(null); setError(false)
    if (!station) return
    api.stationDetail(station.source, station.station_id).then(setDetail).catch(() => setError(true))
  }, [station])

  if (!station) return <section className="panel inspector-panel"><header className="panel-header"><h2>Station inspector</h2></header><div className="empty-state">EMPTY / Select a station</div></section>

  const code = statusCode(station.status_label)

  return (
    <section className="panel inspector-panel">
      <header className="panel-header"><h2>Station inspector</h2><span className={code === 'OK' ? 'status-code' : 'status-code alert'}>{code}</span></header>
      {error ? <div className="empty-state">ERR / Detail unavailable</div> : !detail ? <div className="skeleton-block">LOADING SNAPSHOT / Station detail</div> : (
        <>
          <dl>
            <div><dt>Station</dt><dd>{detail.station.station_name ?? detail.station.station_id}</dd></div>
            <div><dt>Station ID</dt><dd>{detail.station.station_id}</dd></div>
            <div><dt>Source</dt><dd>{detail.station.source}</dd></div>
            <div><dt>Observed</dt><dd>{formatLocal(detail.station.observed_at)}</dd></div>
            <div><dt>Bikes</dt><dd>{detail.station.bikes_available}</dd></div>
            <div><dt>Docks</dt><dd>{detail.station.docks_available}</dd></div>
            <div><dt>Occupancy</dt><dd>{detail.station.occupancy_pct == null ? 'UNAVAILABLE' : `${detail.station.occupancy_pct}%`}</dd></div>
            <div><dt>History</dt><dd>{detail.history.length} readings</dd></div>
          </dl>
          <div className="history-list" aria-label="Recent station readings">
            <div className="history-header"><span>Recent readings</span><span>{detail.history.length}</span></div>
            {detail.history.length ? detail.history.map((reading) => {
              const readingCode = statusCode(reading.status_label)
              return (
                <div className="history-row" key={reading.observed_at}>
                  <span>{formatLocal(reading.observed_at)}</span>
                  <span>{reading.bikes_available} bikes / {reading.docks_available} docks</span>
                  <span className={readingCode === 'OK' ? 'status-code' : 'status-code alert'}>{readingCode}</span>
                </div>
              )
            }) : <div className="empty-state">EMPTY / No readings</div>}
          </div>
        </>
      )}
    </section>
  )
}
