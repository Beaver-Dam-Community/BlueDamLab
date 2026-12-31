import { useEffect, useState } from 'react'
import type { Selection } from './CheckHistory'
import { Difference, type Pair } from './ReportPair'
import { pageWorkspace, workspaceId, type GradeSnapshot } from './model'
import { isBaseline } from './visitStorage'

type Props = {
  scenario: Selection['scenario']
  state: GradeSnapshot
  previous?: { revision?: number; score: number }
  partial?: boolean
}

// Only disclose the comparison on request. The initial worksheet first
// asks for a prediction, and older histories can lack an exact revision.
export function CheckChanges({ scenario, state, previous, partial }: Props) {
  const [open, expand] = useState(false)
  if (!workspaceId || !state.report || !previous?.revision || isBaseline(scenario, state)) return null
  const { attempt, revision } = state
  return (
    <details className="card check-changes no-print" onToggle={e => expand(e.currentTarget.open)}>
      <summary>Compare with {partial ? 'last available' : 'previous'} check</summary>
      {open && (
        <Replay key={[scenario, attempt, previous.revision, revision].join('/')}
          selection={{ scenario, attempt, baseline: previous.revision, current: revision }}
          before={previous.score} after={state.report.score} />
      )}
    </details>
  )
}

function Replay({ selection, before, after }: { selection: Selection; before: number; after: number }) {
  const [result, show] = useState<Pair>()
  const [error, warn] = useState('')
  const [retry, reload] = useState(0)
  const { scenario, attempt, baseline, current } = selection
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    show(undefined)
    warn('')
    async function compare() {
      try {
        const response = await fetch('/api/history', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Lab-Workspace': workspaceId },
          body: JSON.stringify({ scenario, attempt, baseline, current }),
          signal,
          redirect: 'error',
        })
        if (signal.aborted) return
        if (response.status === 409 || (response.ok && pageWorkspace(response) !== workspaceId))
          return warn('The saved attempt changed. Reopen the original incident to compare checks.')
        if (response.status === 400)
          return warn('One of these checks is unavailable. Review the saved checks in Workspace history.')
        if (!response.ok) throw new Error()
        const pair = await response.json()
        if (signal.aborted) return
        if (pair.status !== 'verified' || pair.scenario !== scenario || pair.before !== before || pair.after !== after)
          return warn('The replay does not match this debrief. Reload the incident and review the saved checks.')
        show({ ...pair, selection: { scenario, attempt, baseline, current } })
      } catch {
        if (!signal.aborted) warn('Could not compare checks. Check the local server and try again.')
      }
    }
    void compare()
    return () => controller.abort()
  }, [scenario, attempt, baseline, current, before, after, retry])

  if (error) return (
    <div role="alert">
      <p>{error}</p>
      <button className="secondary" onClick={() => reload(n => n + 1)}>Retry comparison</button>
    </div>
  )
  return result
    ? <Difference result={result} inline />
    : <p role="status">Replaying both checks…</p>
}
