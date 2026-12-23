interface Props {
  search: string
  source: string
  status: string
  sources: string[]
  statuses: string[]
  onSearch: (value: string) => void
  onSource: (value: string) => void
  onStatus: (value: string) => void
  onReset: () => void
}

export function Filters({
  search,
  source,
  status,
  sources,
  statuses,
  onSearch,
  onSource,
  onStatus,
  onReset,
}: Props) {
  const hasActiveFilter = Boolean(search.trim() || source || status)

  return (
    <section className="panel filters-panel" aria-label="Station filters">
      <header className="panel-header">
        <h2>Filters</h2>
        {hasActiveFilter ? (
          <button type="button" className="clear-btn" onClick={onReset}>
            RESET
          </button>
        ) : null}
      </header>
      <label>
        Search
        <input
          value={search}
          onChange={(event) => onSearch(event.target.value)}
          placeholder="Station name or ID"
        />
      </label>
      <label>
        Source
        <select value={source} onChange={(event) => onSource(event.target.value)}>
          <option value="">All sources</option>
          {sources.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
      <label>
        Status
        <select value={status} onChange={(event) => onStatus(event.target.value)}>
          <option value="">All statuses</option>
          {statuses.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
    </section>
  )
}
