import { useEffect, useRef, useState } from 'react'
import type { ConnectionState, Station } from './types'

export const STALE_AFTER_MS = 10 * 60 * 1000

interface SnapshotMessage { type: 'snapshot'; stations: Station[] }
interface UpdatesMessage { type: 'updates'; stations: Station[] }

export function stationKey(station: Station): string {
  return `${station.source}:${station.station_id}`
}

export function useLiveStations() {
  const [stations, setStations] = useState<Record<string, Station>>({})
  const [connectionState, setConnectionState] = useState<ConnectionState>('CONNECTING')
  const [lastMessageAt, setLastMessageAt] = useState<number | null>(null)
  const socketRef = useRef<WebSocket | null>(null)
  const retryRef = useRef(1)
  const lastMessageRef = useRef<number | null>(null)

  useEffect(() => {
    let stopped = false
    let reconnectTimer = 0

    const connect = () => {
      if (stopped) return
      setConnectionState(retryRef.current === 1 ? 'LOADING SNAPSHOT' : 'RECONNECTING')
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      const socket = new WebSocket(`${protocol}//${window.location.host}/ws`)
      socketRef.current = socket

      socket.onopen = () => {
        retryRef.current = 1
        setConnectionState('LOADING SNAPSHOT')
      }
      socket.onmessage = (event) => {
        const message = JSON.parse(event.data) as SnapshotMessage | UpdatesMessage
        const receivedAt = Date.now()
        lastMessageRef.current = receivedAt
        setLastMessageAt(receivedAt)
        if (message.type === 'snapshot') {
          setStations(Object.fromEntries(message.stations.map((station) => [stationKey(station), station])))
          setConnectionState('LIVE')
        }
        if (message.type === 'updates') {
          setStations((current) => {
            const next = { ...current }
            message.stations.forEach((station) => { next[stationKey(station)] = station })
            return next
          })
          setConnectionState('LIVE')
        }
      }
      socket.onerror = () => setConnectionState('RECONNECTING')
      socket.onclose = () => {
        if (stopped) return
        setConnectionState('RECONNECTING')
        const delay = Math.min(1000 * 2 ** (retryRef.current - 1), 30000)
        retryRef.current += 1
        reconnectTimer = window.setTimeout(connect, delay)
      }
    }

    connect()
    const staleTimer = window.setInterval(() => {
      setConnectionState((current) => {
        if (current === 'RECONNECTING' || current === 'CONNECTING') return current
        if (lastMessageRef.current && Date.now() - lastMessageRef.current >= STALE_AFTER_MS) return 'STALE'
        return current
      })
    }, 1000)

    return () => {
      stopped = true
      window.clearTimeout(reconnectTimer)
      window.clearInterval(staleTimer)
      socketRef.current?.close()
    }
  }, [])

  return { stations: Object.values(stations), connectionState, lastMessageAt }
}
