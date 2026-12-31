import { useEffect, useRef, useState } from 'react'
import { Download, RefreshCw } from 'lucide-react'
import { downloadJson } from './downloadJson'
import { isWorksheet, scopedKey, visitStorage } from './visitStorage'
import { WorksheetQuestion, type Worksheet, type Prediction } from './Worksheet'

type Attempt = {
  attempt: number
  revision?: number
  score: number | null
  recheck?: boolean
  previousVerification?: boolean
}
const worksheetOrder = ['s3-003', 'iam-001', 'trail-001', 'kms-001'] as const
export type Attempts = Partial<Record<typeof worksheetOrder[number], Attempt>>
type AttemptSelection = {
  scenario: keyof Attempts
  attempt: number
  activeAttempt?: number
}
export type Selection = AttemptSelection & {
  baseline: number
  current: number
  listed?: [SavedCheck, SavedCheck]
}
type SavedCheck = { revision: number; checked: string; score: number }
export type Inspection = AttemptSelection & { check: SavedCheck }
type History = { checks: SavedCheck[]; skipped: number; readRevision: number; worksheet?: Worksheet }

type CopyProps = Inspection & {
  workspace: string
  explain: (target: Inspection) => void
  title: string
}

function CheckActions({ workspace, scenario, attempt, activeAttempt, check, title, explain }: CopyProps) {
  const active = useRef<AbortController | null>(null)
  const [error, warn] = useState('')
  const [busy, lock] = useState(false)
  // A selection change unmounts this revision. Drop a late response.
  useEffect(() => () => active.current?.abort(), [])

  async function save() {
    if (active.current) return
    const { revision, score, checked } = check
    const { signal } = (active.current = new AbortController())
    lock(true)
    warn('')
    try {
      const response = await fetch('/api/history', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Lab-Workspace': workspace },
        body: JSON.stringify({ scenario, attempt, activeAttempt, revision }),
        signal,
        redirect: 'error',
      })
      const data = await response.json()
      if (signal.aborted) return
      if (data.error) return warn(data.error)
      const copy = data.copy
      if (!response.ok || data.status !== 'verified' || copy?.scenario !== scenario || copy.mode !== 'local' ||
          copy.attempt !== attempt || copy.revision !== revision || copy.report?.score !== score ||
          copy.replayCopy?.source !== 'workspace-history' || copy.replayCopy.checked !== checked) {
        return warn('The saved check changed. Refresh the list before downloading.')
      }
      downloadJson(copy, `${scenario}-local-replay-a${attempt}-r${revision}-score${score}.json`)
    } catch {
      if (!signal.aborted) warn('Could not download the replay copy. Check the local server and try again.')
    } finally {
      active.current = null
      if (!signal.aborted) lock(false)
    }
  }

  return (
    <>
      <div className="check-actions">
        <button className="secondary" aria-label={'Explain grade · ' + title + ' · Revision ' + check.revision}
          onClick={() => explain({ scenario, attempt, activeAttempt, check })}>
          Explain grade
        </button>
        <button className="secondary" onClick={save} disabled={busy}
          aria-label={'Download replay copy · ' + title + ' · Revision ' + check.revision}>
          <Download aria-hidden="true" /> {busy ? 'Checking grade…' : 'Download replay copy'}
        </button>
      </div>
      {error && <p className="bad" role="alert">{error}</p>}
    </>
  )
}

function CheckSelect({ id, title, checks, value, choose, ...scope }: Omit<CopyProps, 'title' | 'check'> & {
  id: string
  title: string
  checks: SavedCheck[]
  value: number
  choose: (revision: number) => void
}) {
  const selected = checks.find(check => check.revision === value)
  return (
    <div>
      <label htmlFor={id}>{title}</label>
      <select id={id} aria-describedby={id + '-date'} value={value} onChange={e => choose(Number(e.target.value))}>
        {checks.map(check => (
          <option key={check.revision} value={check.revision}>
            Revision {check.revision} · {check.score}/100
          </option>
        ))}
      </select>
      <small id={id + '-date'}>{selected?.checked.slice(0, 19).replace('T', ' ')} UTC</small>
      {selected && <CheckActions key={value} {...scope} title={title} check={selected} />}
    </div>
  )
}

function firstIncident(attempts: Attempts) {
  if (isWorksheet) {
    try {
      const saved = visitStorage().getItem(scopedKey('worksheet')) as keyof Attempts | null
      if (saved && Object.hasOwn(attempts, saved)) return saved
    } catch { /* The first available case also works without browser storage. */ }
  }
  return Object.keys(attempts)[0] as keyof Attempts
}

export function CheckHistory({ workspace, attempts, busy, reset, compare }: {
  workspace: string
  attempts: Attempts
  busy: boolean
  reset: () => void
  compare: (selection: Selection | Inspection, prediction?: Prediction) => void
}) {
  const picker = useRef<HTMLSelectElement>(null)
  const [scenario, select] = useState(() => firstIncident(attempts))
  const [history, show] = useState<History>()
  const [earlier, list] = useState<number[]>([])
  const [archive, selectArchive] = useState<number>()
  const [error, warn] = useState('')
  const [refresh, reload] = useState(0)
  const [baseline, start] = useState(0)
  const [current, end] = useState(0)
  const [choice, predict] = useState<number | null>(null)
  const [expanded, expand] = useState(false)
  // The parent remounts this picker when the set of readable attempts changes.
  const { attempt: active, revision, score } = attempts[scenario]!
  const attempt = archive ?? active
  const activeAttempt = archive === undefined ? undefined : active
  const changed = !archive && history && revision !== undefined && revision > history.readRevision
  const scope = { workspace, scenario, attempt, activeAttempt, explain: compare }
  const sheet = isWorksheet && attempt === 1 ? history?.worksheet : undefined
  const examples = sheet && sheet.current === current && sheet.baseline === baseline
  const compact = examples && history?.checks.length === 2
  const newest = history?.checks[0]?.revision
  const previous = history?.checks[1]?.revision
  const reference = sheet?.current ?? history?.checks.at(-1)?.revision
  const latest = newest === current && previous === baseline
  const firstCheck = history?.checks.find(check => check.revision === baseline)
  const lastCheck = history?.checks.find(check => check.revision === current)
  const passed = isWorksheet && !archive && worksheetOrder.every(id => attempts[id]?.attempt === 1)
    ? worksheetOrder.filter(id => attempts[id]?.score === 100 && !attempts[id]?.recheck)
    : []
  const next = worksheetOrder.find(id => !passed.includes(id))

  function chooseScenario(id: keyof Attempts) {
    if (id === scenario) return
    reset()
    show(undefined)
    list([])
    selectArchive(undefined)
    select(id)
  }

  useEffect(() => {
    if (isWorksheet) {
      try { visitStorage().setItem(scopedKey('worksheet'), scenario) } catch { /* Selection is optional. */ }
    }
    const controller = new AbortController()
    const { signal } = controller
    show(undefined)
    predict(null)
    expand(false)
    warn('')
    async function load() {
      try {
        const response = await fetch('/api/history', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Lab-Workspace': workspace },
          body: JSON.stringify({ scenario, attempt, activeAttempt }),
          redirect: 'error',
          signal,
        })
        const data = await response.json()
        if (signal.aborted) return
        if (data.error) return warn(data.error)
        if (!response.ok || !Array.isArray(data.checks) || data.scenario !== scenario || data.attempt !== attempt)
          throw new Error()
        if (!activeAttempt) list(data.earlierAttempts ?? [])
        show(data)
        start(data.checks[1]?.revision ?? 0)
        end(data.checks[0]?.revision ?? 0)
      } catch {
        if (!signal.aborted) warn('Could not load saved checks. Check the local server and refresh the list.')
      }
    }
    void load()
    return () => controller.abort()
  }, [workspace, scenario, attempt, activeAttempt, refresh])

  return (
    <div className="pair-history">
      {!isWorksheet && <p>Explain one grade or compare two checks. A replay copy contains the submitted answers and grade, without the rest of your history.</p>}
      <div className="group">
        <label>Incident
          <select ref={picker} value={scenario} onChange={event => chooseScenario(event.target.value as keyof Attempts)}>
            {Object.entries(attempts).map(([id, item]) => (
              <option key={id} value={id}>{id.toUpperCase()}{!earlier.length && ' · Attempt ' + item.attempt}</option>
            ))}
          </select>
        </label>
        {earlier.length > 0 && (
          <label>Saved attempt
            <select value={attempt} onChange={event => {
              const next = Number(event.target.value)
              if (next === attempt) return
              reset()
              show(undefined)
              selectArchive(next === active ? undefined : next)
            }}>
              <option value={active}>Attempt {active} · Current</option>
              {earlier.map(id => <option key={id} value={id}>Attempt {id} · Earlier</option>)}
            </select>
          </label>
        )}
        <button className="secondary" onClick={() => { reset(); reload(n => n + 1) }}>
          <RefreshCw aria-hidden="true" /> {changed ? 'Load latest checks' : 'Refresh list'}
        </button>
      </div>
      {/* The check list expands above the report button. Wait for its final height before offering a jump. */}
      {history && !changed && !error && passed.includes(scenario) && (
        <div className="worksheet-progress">
          <strong role="status">{passed.length} of {worksheetOrder.length} incidents passed</strong>
          {next ? (
            <button className="secondary" onClick={() => {
              chooseScenario(next)
              picker.current?.focus()
              picker.current?.scrollIntoView({ block: 'center' })
            }}>
              Next · {next.toUpperCase()}
            </button>
          ) : (
            <a href="#demo-reports">Go to demo reports</a>
          )}
        </div>
      )}
      {archive && (
        <div className="history-archive">
          <span role="status">Reviewing attempt {attempt}. Your current attempt {active} stays unchanged.</span>
          {!!history?.checks.length && (
            <details>
              <summary>Try this repair again</summary>
              Download a replay copy. Start a temporary demo with your filename in place of report.json.
              <code>python lab.py demo --from-report "report.json"</code>
            </details>
          )}
        </div>
      )}
      {changed && (
        <p className="history-update" role="status">
          {score === null ? 'This attempt has newer edits.' : 'A newer check scored ' + score + '/100.'}{' '}
          Load the latest checks to update this list.
        </p>
      )}
      {error && <p role="alert" className="bad">{error}</p>}
      {!history && !error && <p role="status">Checking saved grades…</p>}
      {history && (
        <>
          {history.skipped > 0 && (
            <p className="bad" role="status">{history.skipped === 1 ? 'One check was' : history.skipped + ' checks were'} skipped because replay failed.</p>
          )}
          {history.checks.length < 2 ? (
            history.checks.length === 1 ? (
              <div className="pair-single">
                <p role="status">One check available. {!archive && 'Grade another repair and refresh to compare.'}</p>
                <strong>Revision {current} · {history.checks[0].score}/100</strong>
                <CheckActions {...scope} title="Saved check" check={history.checks[0]} />
              </div>
            ) : (
              <p role="status">
                No checks available. {!archive && 'Grade a repair in this attempt, then refresh the list. '}
                Older scores without saved answers cannot be replayed here.
              </p>
            )
          ) : (
            <>
              {history.checks.length > 2 && (
                <div className="pair-shortcuts" role="group" aria-label="Select a comparison">
                  {sheet && (
                    <button className="secondary" aria-pressed={!!examples}
                      onClick={() => { reset(); start(sheet.baseline); end(sheet.current) }}>
                      Original A and B
                    </button>
                  )}
                  {reference !== undefined && newest !== undefined && reference !== previous && reference < newest && (
                    <button className="secondary" aria-pressed={reference === baseline && newest === current}
                      onClick={() => { reset(); start(reference); end(newest) }}>
                      {sheet ? 'Repair B to latest' : 'Oldest to latest'}
                    </button>
                  )}
                  <button className="secondary" aria-pressed={latest}
                    onClick={() => { reset(); start(history.checks[1].revision); end(history.checks[0].revision) }}>
                    Latest two checks
                  </button>
                </div>
              )}
              {examples && (
                <WorksheetQuestion sheet={sheet} scenario={scenario} choice={choice}
                  choose={i => { reset(); predict(i) }} />
              )}
              {compact && (
                <button className="link worksheet-files" aria-expanded={expanded}
                  aria-controls="worksheet-checks" onClick={() => expand(v => !v)}>
                  {expanded ? 'Hide check details' : 'Check details and downloads'}
                </button>
              )}
              <div id="worksheet-checks" hidden={compact && !expanded} className="pair-files">
                <CheckSelect {...scope} id="earlier" title={examples ? 'Earlier check · A' : 'Earlier check'} checks={history.checks.slice(1)} value={baseline}
                  choose={revision => {
                    reset()
                    start(revision)
                    if (revision >= current) end(history.checks[0].revision)
                  }} />
                <CheckSelect {...scope} id="later" title={examples ? 'Later check · B' : 'Later check'} value={current}
                  checks={history.checks.filter(check => check.revision > baseline)}
                  choose={revision => {
                    reset()
                    end(revision)
                  }} />
              </div>
              <button className="primary" disabled={busy || !firstCheck || !lastCheck}
                onClick={() => {
                  if (!firstCheck || !lastCheck) return
                  compare({ scenario, attempt, activeAttempt, baseline, current, listed: [firstCheck, lastCheck] },
                    examples ? { scenario, sheet, choice } : undefined)
                }}>
                Compare grades
              </button>
            </>
          )}
        </>
      )}
    </div>
  )
}
