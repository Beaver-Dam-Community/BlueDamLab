import { useEffect, useId, useRef, useState } from 'react'
import { workspaceId } from './model'
import './handoffPractice.css'

const verdicts = ['Supported', 'Contradicted', 'Unknown'] as const
type Verdict = typeof verdicts[number]
type Claim = { statement: string; verdict: Verdict; evidence: string }

function Statement({ claim }: { claim: Claim }) {
  const group = useId()
  const [choice, choose] = useState<Verdict>()
  const reason = useRef<HTMLDivElement>(null)
  const correct = choice === claim.verdict
  useEffect(() => {
    if (choice) reason.current?.scrollIntoView({ block: 'nearest' })
  }, [choice])
  return (
    <fieldset>
      <legend>{claim.statement}</legend>
      <div className="handoff-options">
        {verdicts.map(verdict => (
          <label key={verdict}>
            <input type="radio" name={group} checked={choice === verdict} onChange={() => choose(verdict)} />
            {verdict}
          </label>
        ))}
      </div>
      <div ref={reason} role="status" aria-atomic="true">
        {choice && (
          <p>
            <b className={correct ? 'good' : 'bad'}>{correct ? 'Correct.' : claim.verdict + '.'}</b>{' '}
            {claim.evidence}
          </p>
        )}
      </div>
    </fieldset>
  )
}

// Practice judgments live only inside the debrief. They never enter a draft,
// the grade, the next visit or any report.
export function HandoffPractice({ claims }: { claims: Claim[] }) {
  if (!workspaceId) return null
  return (
    <details className="card handoff-practice no-print">
      <summary>Practice a handoff <span>Optional · {claims.length} statements</span></summary>
      <div role="region" aria-label="Handoff practice">
        <p>What can you tell the next shift? Use the evidence from this check.
          Choose Unknown when the records cannot settle a claim. Your choices stay here and do not affect the score.</p>
        {claims.map(claim => <Statement key={claim.statement} claim={claim} />)}
      </div>
    </details>
  )
}
