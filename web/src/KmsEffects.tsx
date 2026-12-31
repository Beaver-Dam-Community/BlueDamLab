import { useEffect, useRef, useState } from 'react'
import { Labels } from './KmsReceipt'
import type { Grade, KeyShift, Plan } from './kmsModel'

function choice(name: keyof Plan, s: KeyShift) {
  if (name === 'kind') return 'Drop Kind=backup'
  if (name === 'desk') return 'Drop Desk=' + s.desk
  if (name === 'match') return 'Use Equals instead of Subset'
  return 'Keep ' + s.grants[name] + ' active'
}

export function KmsEffects({ s, report }: { s: KeyShift; report: Grade }) {
  const [selected, select] = useState<keyof Plan>()
  const result = s.effects.find(effect => effect.setting === selected)
  const feedback = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (result) feedback.current?.scrollIntoView({ block: 'nearest' })
  }, [result])
  return (
    <details className="card km-effects no-print">
      <summary>What did each change protect?</summary>
      <div>
        <p>Undo one change in batch {s.batch} and keep the rest of your plan. Predict which jobs would
          fail a check, then choose a change. Your 100/100 and history stay the same.</p>
        <div className="group" role="group" aria-label="Undo one change for comparison">
          {s.effects.map(({ setting }) => (
            <button key={setting} className="secondary" aria-pressed={setting === selected}
              onClick={() => select(setting)}>
              {choice(setting, s)}
            </button>
          ))}
        </div>
        <div ref={feedback} role="status" aria-atomic="true">
          {result && (
            <div className="km-if">
              <b>With this change undone · {result.score}/100</b>
              {result.misses.map(miss => {
                const receipt = report.results.find(row => row.id === miss.id)!
                const grants = miss.grants.map(key => s.grants[key]).join(' + ')
                return (
                  <div key={miss.id}>
                    <strong>{receipt.label}</strong> · {miss.id} · {receipt.actor}
                    <Labels labels={receipt.context} />
                    <span>{receipt.outcome} → {miss.outcome} · {grants || 'No matching grant'}</span>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </details>
  )
}
