export function Skeleton({ stage }: { stage: string }) {
  return <div className="skeleton-block"><span>{stage}</span><div className="skeleton-line" /><div className="skeleton-line" /><div className="skeleton-line" /></div>
}
