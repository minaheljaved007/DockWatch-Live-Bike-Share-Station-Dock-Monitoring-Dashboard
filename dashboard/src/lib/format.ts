export function formatCount(value: number | null | undefined): string {
  return typeof value === 'number' ? value.toLocaleString() : 'UNAVAILABLE'
}

export function formatAge(iso: string | null): string {
  if (!iso) return 'STALE'
  const ageSeconds = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000))
  if (ageSeconds < 60) return `${ageSeconds}s ago`
  const minutes = Math.floor(ageSeconds / 60)
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  return `${hours}h ago`
}

export function formatLocal(iso: string): string {
  return new Intl.DateTimeFormat(undefined, {
    year: 'numeric', month: 'short', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    timeZoneName: 'short',
  }).format(new Date(iso))
}

export function statusCode(status: string): string {
  const codes: Record<string, string> = {
    'Empty Alert': 'EMPTY',
    'Full Dock Alert': 'FULL',
    'Low Bikes': 'LOW',
    'Nearly Full': 'NEAR FULL',
    Balanced: 'OK',
    OFFLINE: 'OFFLINE',
  }
  return codes[status] ?? 'OK'
}
