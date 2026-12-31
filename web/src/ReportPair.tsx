import { useEffect, useRef, useState } from 'react'
import { ArrowRight, ChevronDown, GitCompareArrows, Printer } from 'lucide-react'

import { CheckHistory, type Attempts, type Inspection, type Selection } from './CheckHistory'
import { isWorksheet } from './visitStorage'
import { SingleReview, type Review } from './SingleReview'
import { ZipReview, replayZip, type DemoReview } from './ZipReview'
import { WorksheetAnswer, type Prediction } from './Worksheet'

export type Pair = {
  selection?: Selection
  prediction?: Prediction
  status: 'verified'
  scenario: string
  before: number
  after: number
  passed: boolean
  changes: { name: string; before: number; after: number }[]
  edits: { name: string; before: string; after: string }[]
  dispatch?: [boolean, boolean]
  registers?: ({ version: string; matches: string; differences: string[] } | null)[]
  onlyInBaseline?: string[]
  onlyInCurrent?: string[]
  access?: { role: string; duty: string; before: string; after: string; required: string }[]
  retained?: { role: string; duty: string; before: string[]; after: string[]; required: string }[]
  batches?: number[]
  keyUsage?: {
    label: string; expected: string | null; before: string; after: string
    previousGrants: string[]; currentGrants: string[]
  }[]
  coverage?: { actor: string; operation: string; before: string; after: string }[]
}

type Mismatch = { status: 'mismatch'; differences: Record<string, string[]> }

class ReportFileError extends Error {}

async function readDownload(file: File, label: string) {
  if (/\.(tmp|crdownload|part|partial|download)$/i.test(file.name))
    throw new ReportFileError(label + ' is still downloading. Wait for the completed JSON file.')
  if (file.size > 256 * 1024)
    throw new ReportFileError(label + ' exceeds 256 KiB. Use python lab.py review for larger reports.')
  if (!file.size || /\.(html?|jsonl|ndjson)$/i.test(file.name))
    throw new ReportFileError(label + ' needs a JSON report. Choose Download report from the debrief.')
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
  } catch {
    throw new ReportFileError('Could not read ' + label + '. Select the original JSON download again.')
  }
}

export function Difference({ result, handout = false, inline = false }: {
  result: Pair
  handout?: boolean
  inline?: boolean
}) {
  const delta = result.after - result.before
  const [before, after] = result.prediction
    ? ['Repair A', 'Repair B']
    : result.selection ? ['Earlier', 'Later'] : ['Baseline', 'Current']
  return (
    <section tabIndex={-1} className="pair-result"
      aria-label={handout ? result.scenario.toUpperCase() + ' explanation' : 'Comparison results'}>
      {!handout && !inline && <h1 className="pair-print-title">BlueDamLab · Local grade comparison</h1>}
      <div className="pair-verdict">
        <strong>{result.scenario.toUpperCase()}</strong>
        <strong className={result.passed ? 'good' : 'bad'}>
          {result.prediction ? after : after + ' repair'} · {result.passed ? 'Passed' : 'Needs work'}
        </strong>
      </div>
      {result.selection && (
        <p className="pair-revisions">
          {result.selection.activeAttempt && 'Earlier · '}Attempt {result.selection.attempt} · Revisions {result.selection.baseline} → {result.selection.current}
        </p>
      )}
      <div className="pair-title">
        <span><small>{before}</small>{result.before}/100</span>
        <ArrowRight aria-label="to" />
        <span><small>{after}</small>{result.after}/100</span>
        <b className={delta < 0 ? 'bad' : delta > 0 ? 'good' : ''}>
          {delta === 0 ? 'Same total' : (delta > 0 ? '+' : '') + delta + ' points'}
        </b>
      </div>
      {result.prediction && <WorksheetAnswer {...result.prediction} />}
      {!inline && isWorksheet && result.selection && (
        <a className="worksheet-open no-print" tabIndex={0} href={'/' + result.selection.scenario}>
          Open current {result.selection.scenario.toUpperCase()} attempt <ArrowRight aria-hidden="true" />
        </a>
      )}
      <p>Both saved grades match local replay.</p>
      {result.changes.length ? (
        <ul>
          {result.changes.map(({ name, before, after }) => (
            <li key={name}>
              <strong>{name}</strong> · {before} → {after} points
            </li>
          ))}
        </ul>
      ) : <p>No point changes.</p>}
      {result.edits.length ? (
        <table className="pair-edits">
          <caption>Submitted changes</caption>
          <thead>
            <tr><th scope="col">Answer</th><th scope="col">{before}</th><th scope="col">{after}</th></tr>
          </thead>
          <tbody>
            {result.edits.map(edit => (
              <tr key={edit.name}>
                <th scope="row">{edit.name}</th>
                <td><span aria-hidden="true">{before}</span><bdi>{edit.before}</bdi></td>
                <td><span aria-hidden="true">{after}</span><bdi>{edit.after}</bdi></td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <p>The submitted answers are the same.</p>}
      {result.dispatch && (
        <p>Dispatch reader · {result.dispatch.map(ok => ok ? 'approved' : 'not approved').join(' → ')}</p>
      )}
      {result.registers?.map((item, i) => (
        <p key={i}>
          <strong>{i === 0 ? before : after} read</strong> · {item ? (
            <>
              <code>{item.version}</code> ({item.matches}) · {item.differences.length
                ? 'Differs from receipt: ' + item.differences.join(', ') : 'Matches receipt'}
            </>
          ) : 'No current register'}
        </p>
      ))}
      {!!result.onlyInBaseline?.length && (
        <p>Original IDs only in {result.selection ? 'earlier check' : 'baseline'} · <code>{result.onlyInBaseline.join(', ')}</code></p>
      )}
      {!!result.onlyInCurrent?.length && (
        <p>Original IDs only in {result.selection ? 'later check' : 'current'} · <code>{result.onlyInCurrent.join(', ')}</code></p>
      )}
      {result.access?.map(c => (
        <p key={c.role + '/' + c.duty}>
          {c.role} / {c.duty} · {c.before} → {c.after} (required {c.required})
        </p>
      ))}
      {result.retained?.map(c => (
        <div className="pair-grant" key={c.role + '/' + c.duty}>
          <strong>{c.role} / {c.duty}</strong>
          <p className={c.required === 'deny' ? 'bad' : 'good'}>
            Still allowed · {c.required === 'deny' ? 'Must be denied' : 'Required for service'}
          </p>
          <p>Grants · {c.before.join(' + ')} → {c.after.join(' + ')}</p>
        </div>
      ))}
      {result.batches && (
        <p>Verification batch · {result.batches.map(n => n || 'legacy').join(' → ')}. Different batches can use different events.</p>
      )}
      {result.keyUsage && result.keyUsage.length > 0 && (
        <div className="pair-usage">
          {result.keyUsage.map(row => (
            <div className="pair-grant" key={row.label}>
              <strong>{row.label}</strong>
              <p className={!row.expected ? '' : row.after === row.expected ? 'good' : 'bad'}>
                {row.before} → {row.after} · {row.expected ? 'Expected ' + row.expected : 'Unscored retry'}
              </p>
              <p>Grants · {row.previousGrants.join(' + ') || 'None'} → {row.currentGrants.join(' + ') || 'None'}</p>
            </div>
          ))}
        </div>
      )}
      {result.coverage?.map(c => (
        <p key={c.actor + '/' + c.operation}>
          {c.actor} / {c.operation} · {c.before} → {c.after}
        </p>
      ))}
      <small>Replay checks the supplied answers. It cannot confirm authorship or the state of an AWS account.</small>
    </section>
  )
}

export function ReportPair({ workspace, attempts }: { workspace: string; attempts?: Attempts }) {
  const [open, setOpen] = useState(isWorksheet)
  const [history, setHistory] = useState(isWorksheet && !!attempts)
  const first = useRef<HTMLInputElement>(null)
  const last = useRef<HTMLInputElement>(null)
  const request = useRef(0)
  const origin = useRef<Element | null>(null)
  const output = useRef<HTMLDivElement>(null)
  const [single, oneFile] = useState(false)
  const [zip, setZip] = useState<File>()
  const [result, show] = useState<Pair | Review | DemoReview>()
  const [error, warn] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!result || (result.status === 'verified' && !(isWorksheet && result.selection))) return
    // Keep the keyboard on a control the learner moved to while a replay was running.
    // Some browsers release focus when the triggering button becomes disabled.
    if (document.activeElement !== document.body && document.activeElement !== origin.current) return
    const panel = output.current?.firstElementChild
    if (panel instanceof HTMLElement && panel.getClientRects().length) {
      panel.focus({ preventScroll: true })
      panel.scrollIntoView({ block: 'start' })
    }
  }, [result])

  function reset() {
    request.current++
    setBusy(false)
    show(undefined)
    warn('')
  }

  // Preserve the selected comparison when only the list of available checks changes.
  const attemptKey = attempts && Object.entries(attempts).map(([id, item]) => id + '/' + item.attempt).join('|')
  useEffect(() => {
    // A dashboard retry can restore an incident. Keep any chosen files,
    // but never pair a previous history result with a new selection.
    if (history) {
      reset()
      if (!attemptKey) setHistory(false)
    }
  }, [attemptKey, history])

  function source(useHistory: boolean) {
    if (history === useHistory) return
    reset()
    setHistory(useHistory)
  }

  function filesChanged() {
    reset()
    const inputs = [first.current?.files?.[0], last.current?.files?.[0]]
    oneFile(!!inputs[0] !== !!inputs[1])
    setZip(inputs.find(file => file && /\.zip$/i.test(file.name)))
  }

  async function files() {
    const baseline = first.current?.files?.[0]
    const current = last.current?.files?.[0]
    const selected = baseline ?? current
    if (single && selected) return { report: await readDownload(selected, 'Report') }
    if (!baseline || !current) {
      const missing = baseline ? last : first
      missing.current?.focus()
      throw new ReportFileError('Choose one local JSON report or two from the same shift.')
    }
    return {
      baseline: await readDownload(baseline, 'Baseline'),
      current: await readDownload(current, 'Current report'),
    }
  }

  async function compare(target?: Selection | Inspection, prediction?: Prediction) {
    reset()
    origin.current = document.activeElement
    const id = request.current
    const inspection = target && 'check' in target ? target : undefined
    const selection = target && 'baseline' in target ? target : undefined
    const reviewing = !!inspection || (!target && single)
    setBusy(true)
    try {
      if (!target && zip) {
        if (!single) return warn('Choose one demo ZIP on its own or two JSON reports.')
        const review = await replayZip(zip, workspace)
        if (id !== request.current) return
        if (typeof review === 'string') return warn(review)
        show(review)
        return
      }
      const body = JSON.stringify(inspection ? {
        scenario: inspection.scenario, attempt: inspection.attempt, activeAttempt: inspection.activeAttempt,
        explain: inspection.check.revision,
      } : selection ?? await files())
      if (id !== request.current) return
      const endpoint = target ? 'history' : reviewing ? 'review' : 'compare'
      const response = await fetch('/api/' + endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Lab-Workspace': workspace },
        body,
        redirect: 'error',
      })
      const data: Pair | Review | Mismatch | { error: string } = await response.json()
      if (id !== request.current) return
      if ('error' in data) return warn(data.error)
      if (reviewing) {
        if (!response.ok || data.status !== 'reviewed') throw new Error()
        if (inspection && (data.scenario !== inspection.scenario || !data.comparison.matches ||
            data.saved?.attempt !== inspection.attempt || data.saved.revision !== inspection.check.revision ||
            data.saved.checked !== inspection.check.checked || data.score !== inspection.check.score)) {
          return warn('The saved check changed. Refresh the list before reviewing.')
        }
        return show(data)
      }
      if (data.status === 'mismatch') {
        const sections = Object.entries(data.differences)
          .map(([label, fields]) => label + ' (' + fields.join(', ') + ')').join(' and ')
        return warn('Saved grade differs from replay in ' + sections +
          (selection ? '. Refresh the list to see reproducible checks.' : '. Check the original downloads and grader version.'))
      }
      if (!response.ok || data.status !== 'verified') throw new Error()
      show({ ...data, selection, prediction })
    } catch (err) {
      if (id === request.current)
        warn(err instanceof ReportFileError
          ? err.message : reviewing
            ? 'Could not review the report. Check the local server and try again.'
            : 'Could not compare reports. Check the local server and try again.')
    } finally {
      if (id === request.current) setBusy(false)
    }
  }

  return (
    <>
      <button className="pair-toggle" aria-expanded={open} aria-controls="compare-reports" onClick={() => setOpen(!open)}>
        <GitCompareArrows /> Compare saved reports <ChevronDown />
      </button>
      <div className="pair-review pair-body" id="compare-reports" hidden={!open}>
        {attempts && (
          <div className="pair-source" role="group" aria-label="Comparison source">
            <button aria-pressed={!history} onClick={() => source(false)}>Downloaded files</button>
            <button aria-pressed={history} onClick={() => source(true)}>Workspace history</button>
          </div>
        )}
        {history && attempts && (
          <CheckHistory key={attemptKey} workspace={workspace} attempts={attempts} busy={busy} reset={reset} compare={compare} />
        )}
        <div hidden={history} className="pair-upload">
          <p>Choose one local JSON report in either field to review its grade. Add a second report from the same shift to compare repairs. You can also review one demo ZIP on its own. Files stay on this device and never change progress.</p>
          <div className="pair-files">
            <label>Baseline report<input type="file" ref={first} accept=".json,application/json,.zip,application/zip" onChange={filesChanged} /></label>
            <label>Current report<input type="file" ref={last} accept=".json,application/json,.zip,application/zip" onChange={filesChanged} /></label>
          </div>
          <div className="group">
            <button className="primary" onClick={() => compare()} disabled={busy}>
              {zip ? 'Review ZIP' : single ? 'Review report' : 'Compare grades'}
            </button>
            <button className="secondary" onClick={() => {
              if (first.current) first.current.value = ''
              if (last.current) last.current.value = ''
              filesChanged()
              first.current?.focus()
            }}>Clear files</button>
          </div>
        </div>
        {error && <p className="bad" role="alert">{error}</p>}
        <div ref={output} role="status" aria-atomic="true">
          {busy ? (history ? 'Checking workspace history…' : zip ? 'Replaying ZIP…' : single ? 'Replaying report…' : 'Replaying both reports…')
            : result?.status === 'bundle' ? <ZipReview result={result} explain={pair => <Difference result={pair} inline />} />
            : result?.status === 'reviewed' ? <SingleReview result={result} />
            : result && <Difference result={result} />}
        </div>
        {result && (
          <button className="secondary pair-print" onClick={() => window.print()}>
            <Printer aria-hidden="true" /> {result.status === 'bundle' ? 'Print score summary' : result.status === 'reviewed' ? 'Print review' : 'Print comparison'}
          </button>
        )}
      </div>
    </>
  )
}
