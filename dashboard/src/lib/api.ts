import type { Health, Station, StationDetail, Summary, TrendPoint } from './types'

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url, { headers: { Accept: 'application/json' } })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json() as Promise<T>
}

export const api = {
  stations: (source = '', status = '') => {
    const params = new URLSearchParams()
    if (source) params.set('source', source)
    if (status) params.set('status', status)
    const query = params.toString()
    return getJson<Station[]>(`/api/stations${query ? `?${query}` : ''}`)
  },
  stationDetail: (source: string, stationId: string) =>
    getJson<StationDetail>(`/api/stations/${encodeURIComponent(source)}/${encodeURIComponent(stationId)}`),
  summary: () => getJson<Summary>('/api/summary'),
  trend: (hours: number, source = '') => {
    const params = new URLSearchParams({ hours: String(hours) })
    if (source) params.set('source', source)
    return getJson<TrendPoint[]>(`/api/trend?${params.toString()}`)
  },
  health: () => getJson<Health>('/api/health'),
}
