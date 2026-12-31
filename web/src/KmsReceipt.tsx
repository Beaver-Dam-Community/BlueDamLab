import type { Outcome, Receipt } from './kmsModel'

export function Labels({ labels }: { labels: Receipt['context'] }) {
  return (
    <span className="km-labels">
      <code>Desk={labels.Desk}</code>
      <code>Kind={labels.Kind}</code>
      {labels.Part && <code className="km-part">Part={labels.Part}</code>}
    </span>
  )
}

export function Decision({ value }: { value: Outcome }) {
  return <span className="km-outcome" data-result={value}>{value}</span>
}
