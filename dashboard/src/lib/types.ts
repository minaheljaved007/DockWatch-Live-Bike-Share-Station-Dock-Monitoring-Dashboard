export type StationStatus =
  | 'Empty Alert'
  | 'Full Dock Alert'
  | 'Low Bikes'
  | 'Nearly Full'
  | 'Balanced'
  | 'OFFLINE'

export interface Station {
  source: string
  station_id: string
  station_name: string | null
  observed_at: string
  bikes_available: number
  ebikes_available: number | null
  docks_available: number
  ebike_range_km: number | null
  occupancy_pct: number | null
  status_label: StationStatus
  is_active: boolean
}

export interface Summary {
  bikes_available: number
  alert_count: number
  last_update: string | null
  latest_batch_latency_seconds: number | null
}

export interface TrendPoint {
  bucket: string
  source: string | null
  bikes_total: number
}

export interface HealthDependency {
  status: 'ok' | 'degraded'
  detail: string | null
}

export interface Health {
  status: 'ok' | 'degraded'
  app_version: string
  environment: string
  postgres: HealthDependency
  redis: HealthDependency
  citybikes_remaining_limit: number | null
}

export interface StationDetail {
  station: Station
  history: Array<{
    observed_at: string
    bikes_available: number
    docks_available: number
    occupancy_pct: number | null
    status_label: StationStatus
    is_active: boolean
  }>
}

export type ConnectionState =
  | 'CONNECTING'
  | 'LOADING SNAPSHOT'
  | 'LIVE'
  | 'RECONNECTING'
  | 'STALE'
