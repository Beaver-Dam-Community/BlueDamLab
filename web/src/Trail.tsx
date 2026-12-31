import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  CircleCheck,
  CircleHelp,
  CircleX,
  ClipboardCheck,
  Download,
  FileText,
  ListFilter,
  Monitor,
  Printer,
  RotateCcw,
  ScanSearch,
  X,
} from 'lucide-react'
import { IncidentMenu, useIncidentMenu } from './IncidentMenu'
import { VerifyReport } from './VerifyReport'
import { ReopenedReport } from './ReopenedReport'
import { RestartChoice, restartNotice } from './RestartChoice'
import { historyWarning, scoreLine, type ScoreRecord } from './scoreHistory'
import { CheckChanges } from './CheckChanges'
import { HandoffPractice } from './HandoffPractice'
import { TrailGuide } from './TrailGuide'
import { GradeReview, reviewItem, stepLabel } from './GradeReview'
import { useGradeWatch } from './GradeWatch'
import { request } from './model'
import { checkpoint, confirmed, ReloadWorkspace, Interrupted, WorkspaceUnavailable, writeError } from './Interrupted'
import { initialStep, isDemo, workspaceKey, visitStorage } from './visitStorage'
import './trail.css'

type Rule = { management: boolean; read: boolean; write: boolean; prefix: string }
type Draft = Rule & { event: string; cause: string }
type AuditEvent = {
  eventID: string
  eventTime: string
  actor: string
  resourceARN: string
  eventCategory: string
  eventName: string
  readOnly: boolean
}
type Row = { event: AuditEvent; recorded: boolean; reason: string; expected?: boolean }
type Report = {
  checked: string
  score: number
  passed: boolean
  checks: { name: string; passed: boolean; points: number; max: number; detail: string }[]
  results: Row[]
}
type Shift = {
  seed: number
  batch?: number
  batchOffset?: number
  attempt: number
  revision: number
  desk: string
  target: string
  starter: Rule
  draft: Draft
  causes: Record<string, string>
  baseline: Row[]
  preview: Row[]
  needsReview?: boolean
  partialHistory?: boolean
  history: (ScoreRecord & { points: number[] })[]
  report: Report | null
}
const steps = ['Briefing', 'Evidence', 'Selectors', 'Debrief']
const icons = [FileText, ScanSearch, ListFilter, ClipboardCheck]
export const trailKey = (s: Pick<Shift, 'attempt' | 'seed'>, workspace?: string) =>
  workspaceKey('trail-001/' + s.seed + '/' + s.attempt, workspace)
const delivered = (rows: Row[]) => rows.filter((r) => r.recorded).map((r) => r.event)
const result = (recorded: boolean) => (recorded ? 'Recorded' : 'Skipped')

function snapshot(s: Shift) {
  const schema = s.batch === undefined ? 'bluedamlab.trail.v1' : 'bluedamlab.trail.v2'
  return { schema, scenario: 'trail-001', mode: 'local', ...s }
}

function download(s: Shift, kind: 'report' | 'draft' | 'journal') {
  const journal = kind === 'journal'
  const payload = kind === 'report' ? snapshot(s) : { scenario: 'trail-001', seed: s.seed, draft: s.draft }
  const body = journal
    ? delivered(s.report!.results)
        .map((event) => JSON.stringify(event) + '\n')
        .join('')
    : JSON.stringify(payload, null, 2)
  const url = URL.createObjectURL(
    new Blob([body], { type: journal ? 'application/x-ndjson' : 'application/json' }),
  )
  const link = document.createElement('a')
  link.href = url
  link.download =
    'trail-001-' +
    (kind === 'draft' ? 'draft' : 'local-' + kind) +
    '-a' +
    s.attempt +
    '-g' +
    (s.batch ?? s.history.length) +
    (kind === 'report' && s.report ? '-score' + s.report.score : '') +
    (journal ? '.jsonl' : '.json')
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 10000)
}

function Scope({ s }: { s: Shift }) {
  return (
    <div className="ta-scope">
      <small>Approved S3 object prefix</small>
      <code>{s.target}</code>
    </div>
  )
}

function ResourcePath({ path, target }: { path: string; target: string }) {
  if (!path.startsWith('arn:aws:s3:::')) return <code>{path}</code>
  // Keep a single copyable ARN. Emphasize the first differing path segment,
  // including the boundary slash for a matching production folder.
  let start = 0
  while (start < target.length && path[start] === target[start]) start++
  const match = start === target.length
  const end = path.indexOf('/', start)
  const from = match ? target.lastIndexOf('/', target.length - 2) + 1 : start
  const to = match ? start : end < 0 ? path.length : end + 1
  return (
    <code>
      {path.slice(0, from)}<mark className={match ? 'ta-inside' : 'ta-outside'}>{path.slice(from, to)}</mark>{path.slice(to)}
    </code>
  )
}

const controls = [
  ['management', 'Management writes', 'UpdateTrail'],
  ['read', 'Object reads', 'GetObject'],
  ['write', 'Object writes', 'PutObject'],
] as const

function Briefing({ s }: { s: Shift }) {
  const logged = delivered(s.baseline).length
  return (
    <>
      <div className="ta-intro">
        <div className="kicker">
          <span className="level">Easy</span> CloudTrail · Local simulation
        </div>
        <h1>The Missing Audit Trail</h1>
        <p>
          The {s.desk.toLowerCase()} desk completed six operations this morning. Only {logged} reached the
          review log. Some omissions were intentional. Which one needs your attention first?
        </p>
      </div>
      <div className="ta-grid">
        <section className="card pad ta-brief">
          <h2>
            <FileText /> Request from the audit lead
          </h2>
          <p>
            Keep a record of every change to the trail. For the production folder below, capture every object
            read and write, including future subfolders.
          </p>
          <Scope s={s} />
          <p>
            Leave the neighboring archive and the sandbox bucket out of this review. Other teams own those
            logs.
          </p>
          <small>
            All six operations succeeded. This exercise changes what gets recorded, not access to the files.
          </small>
        </section>
        <section className="card pad">
          <h2>
            <ClipboardCheck /> Handoff checklist
          </h2>
          <ol className="ta-tasks">
            <li>
              <b>Reconcile the log</b>
              <small>Identify the first required gap and diagnose the original collector.</small>
            </li>
            <li>
              <b>Repair the selector</b>
              <small>Compare the original delivery with a replay of the six operations.</small>
            </li>
            <li>
              <b>Verify the next batch</b>
              <small>Check fresh records. Explain both the inclusions and the exclusions.</small>
            </li>
          </ol>
        </section>
      </div>
      <section className="card pad ta-basics" aria-label="CloudTrail basics">
        <h2><BookOpen /> How CloudTrail records activity</h2>
        <p>A selector decides which operations reach this log. Check the event type first, then the object path.</p>
        <div className="ta-grid">
          <div>
            <b>Management events</b>
            <small><code>UpdateTrail</code> changes the trail configuration. The S3 folder filter does not apply.</small>
          </div>
          <div>
            <b>Data events</b>
            <small><code>GetObject</code> reads a file. <code>PutObject</code> writes one. The operation and the start of its resource name (ARN) must both match.</small>
          </div>
        </div>
      </section>
      <div className="ta-note">
        <b>Why two batches?</b> A replay explains what the draft would have collected. It cannot recover
        missing historical records. The grade uses new activity.
      </div>
    </>
  )
}

function Original({ s }: { s: Shift }) {
  return (
    <div className="ta-original">
      {controls.map(([key, label]) => (
        <span key={key}>
          {label} <b>{s.starter[key] ? 'On' : 'Off'}</b>
        </span>
      ))}
      <small>
        Object ARN starts with <code>{s.starter.prefix}</code>
      </small>
    </div>
  )
}

type Editor = { s: Shift; edit: (patch: Partial<Draft>) => void }
function Evidence({ s, edit }: Editor) {
  const [filter, setFilter] = useState('All')
  const rows = s.baseline.filter((r) => filter === 'All' || result(r.recorded) === filter)
  const selected = s.baseline.find((row) => row.event.eventID === s.draft.event)
  const hidden = selected && !rows.includes(selected)
  const reveal = () => {
    setFilter('All')
    requestAnimationFrame(() => document.querySelector<HTMLInputElement>('.ta-receipt input:checked')?.focus())
  }
  return (
    <>
      <div>
        <h1>Find the first gap</h1>
        <p>
          Compare the desk receipts with the original delivery. The log must include trail changes and
          activity under the approved prefix.
        </p>
      </div>
      <Scope s={s} />
      <section className="card pad">
        <h2>Original selector</h2>
        <Original s={s} />
        <details>
          <summary>Inspect delivered events ({delivered(s.baseline).length})</summary>
          <pre>{JSON.stringify(delivered(s.baseline), null, 2)}</pre>
        </details>
      </section>
      <section className="card pad">
        <div className="row">
          <h2>Desk receipts · UTC</h2>
          <div className="group" role="group" aria-label="Filter receipts">
            {['All', 'Recorded', 'Skipped'].map((f) => (
              <button key={f} className="secondary" aria-pressed={filter === f} onClick={() => setFilter(f)}>
                {f}
              </button>
            ))}
          </div>
        </div>
        <small className="ta-key">
          Compare each path with the approved prefix. The highlight shows the matching folder or where the names diverge.
        </small>
        <div role="status">
          {selected && hidden && (
            <div className="ta-pinned">
              <div>
                <b>Selected record · {selected.event.eventID}</b>
                <small>{selected.event.eventTime} UTC · {selected.event.eventName} · {selected.event.actor} · {result(selected.recorded)}</small>
                <ResourcePath path={selected.event.resourceARN} target={s.target} />
              </div>
              <button className="secondary" onClick={reveal}>Show selected record</button>
            </div>
          )}
        </div>
        <fieldset className="ta-records">
          <legend>Which required event was missed first?</legend>
          {rows.map(({ event: e, recorded }) => (
            <label key={e.eventID} className="ta-receipt">
              <input
                type="radio"
                name="event"
                checked={s.draft.event === e.eventID}
                onChange={() => edit({ event: e.eventID })}
              />
              <span>
                <b>{e.eventID}</b>
                <small>{e.eventTime}</small>
              </span>
              <span>
                <b>{e.eventName}</b> · {e.actor}
                <ResourcePath path={e.resourceARN} target={s.target} />
              </span>
              <span className="ta-tag">{result(recorded)}</span>
            </label>
          ))}
        </fieldset>
        {!hidden && <small>Selected record · {s.draft.event || 'None yet'}</small>}
      </section>
      <fieldset className="card pad ta-causes">
        <legend>What explains the gap?</legend>
        {Object.entries(s.causes).map(([key, label]) => (
          <label key={key}>
            <input
              type="radio"
              name="cause"
              checked={s.draft.cause === key}
              onChange={() => edit({ cause: key })}
            />
            {label}
          </label>
        ))}
      </fieldset>
      <details className="ta-note">
        <summary>Hint · Separate delivery from scope</summary>
        <p>
          A delivered configuration change shows that the trail is working. Compare the operation and folder
          of each missing production receipt.
        </p>
      </details>
    </>
  )
}

function Results({ rows, target, baseline }: { rows: Row[]; target: string; baseline?: Row[] }) {
  return (
    <div className="ta-results">
      {rows.map((r) => {
        const e = r.event
        const was = baseline?.find((row) => row.event.eventID === e.eventID)?.recorded
        const changed = was !== undefined && was !== r.recorded
        return (
          <div className={'ta-record' + (changed ? ' ta-changed' : '')} key={e.eventID}
            data-mismatch={was === undefined && r.expected !== r.recorded ? true : undefined}>
            <div>
              <b>
                {e.eventID} · {e.actor} / {e.eventName}
              </b>
              <ResourcePath path={e.resourceARN} target={target} />
            </div>
            <span>
              {changed && <small className="ta-diff">{r.recorded ? 'Newly recorded' : 'No longer recorded'}</small>}
              {was !== undefined ? result(was) + ' → ' : 'Expected ' + result(!!r.expected) + ' · '}
              <b className={was === undefined && r.expected !== r.recorded ? 'ta-miss' : ''}>
                {result(r.recorded)}
              </b>
              {was === undefined && r.expected !== r.recorded && (
                <small className="ta-miss">{r.expected ? 'Missing required event' : 'Outside approved scope'}</small>
              )}
              <small>{r.reason}</small>
            </span>
          </div>
        )
      })}
    </div>
  )
}

function Selectors({ s, edit, pending }: Editor & { pending: boolean }) {
  const p = s.draft.prefix
  const [onlyChanges, setOnlyChanges] = useState(false)
  const [cleaned, setCleaned] = useState(false)
  function changePrefix(raw: string) {
    // Match Python str.isprintable(). An ordinary space is literal, as are
    // case, asterisks and slashes. Never repair the scope for the learner.
    const prefix = raw.replace(/[\p{C}\p{Z}]/gu, c => c === ' ' ? c : '')
    setCleaned(raw !== prefix)
    if (prefix !== p) edit({ prefix })
  }
  const before = new Set(delivered(s.baseline).map((event) => event.eventID))
  const changed = s.preview.filter((row) => before.has(row.event.eventID) !== row.recorded)
  const added = delivered(changed).length
  const removed = changed.length - added
  return (
    <>
      <div>
        <h1>Repair the selector</h1>
        <p>
          Before editing, predict which receipts will change. Each edit replays the original six operations.
          Use Changes only to compare your prediction with the draft.
        </p>
      </div>
      <Scope s={s} />
      <div className="ta-grid ta-editor">
        <section className="card pad">
          <div className="row">
            <h2>Draft selector</h2>
            <button className="secondary" onClick={() => {
              setCleaned(false)
              edit(s.starter)
            }}>
              Restore settings
            </button>
          </div>
          {controls.map(([key, label, op]) => (
            <label className="ta-switch" key={key}>
              <input
                type="checkbox"
                checked={s.draft[key]}
                onChange={(e) => edit({ [key]: e.currentTarget.checked })}
              />
              <span>
                {label}
                <small>
                  {op} · Originally {s.starter[key] ? 'on' : 'off'}
                </small>
              </span>
            </label>
          ))}
          <label className="ta-prefix">
            Object ARN starts with
            <textarea
              rows={3}
              maxLength={200}
              value={p}
              spellCheck={false}
              aria-describedby="prefix-help"
              onChange={(e) => changePrefix(e.currentTarget.value)}
            />
          </label>
          <small id="prefix-help">
            {cleaned && (
              <span role="status">Removed hidden formatting. Check the visible prefix before grading. </span>
            )}
            {!p
              ? 'No object events selected.'
              : p.includes('*') || !p.startsWith('arn:aws:s3:::') || p !== p.trim()
                ? 'Use a literal S3 ARN prefix without wildcards or surrounding spaces.'
                : 'The match is literal and case-sensitive. A slash changes the scope.'}
          </small>
          <details>
            <summary>See original settings</summary>
            <Original s={s} />
          </details>
        </section>
        <section className="card pad" aria-busy={pending}>
          <div className="row">
            <h2>Replay · before → after</h2>
            <small role="status">
              {pending ? 'Updating replay…' : delivered(s.preview).length + ' of 6 recorded'}
            </small>
          </div>
          <div className="ta-delta">
            <small role="status">
              {pending ? 'Comparing…' : changed.length
                ? added + ' newly recorded · ' + removed + ' no longer recorded'
                : 'No delivery changes'}
            </small>
            <button className="secondary" aria-pressed={onlyChanges} onClick={() => setOnlyChanges(!onlyChanges)}>
              Changes only
            </button>
          </div>
          {onlyChanges && !changed.length ? (
            <p>Delivery matches the original log. Turn off Changes only to see all six receipts.</p>
          ) : (
            <Results rows={onlyChanges ? changed : s.preview} baseline={s.baseline} target={s.target} />
          )}
        </section>
      </div>
      <div className="ta-note">
        {s.draft.event && s.draft.cause ? 'Diagnosis saved' : 'Diagnosis incomplete'} ·{' '}
        {s.draft.event || 'No record selected'} · {s.causes[s.draft.cause] || 'No cause selected'}
        <p>Each check uses six fresh operations. Files, subfolders and event order change. The same eight checks apply.</p>
      </div>
    </>
  )
}

function VerificationEvents({ report, target }: { report: Report; target: string }) {
  const [onlyIssues, filter] = useState(false)
  const rows = report.results
  const required = rows.filter(row => row.expected)
  const missing = required.filter(row => !row.recorded).length
  const outside = rows.length - required.length
  const extra = rows.filter(row => !row.expected && row.recorded).length
  const issues = missing + extra
  return (
    <section className="card pad ta-verification" aria-label="Verification events">
      <h2>Next batch · expected and observed</h2>
      <p className="muted">
        The lab shows all six requests. Only recorded events appear in the exported log.
        Compare actors and operations across checks because event IDs change.
      </p>
      <div className="ta-outcomes">
        <div>
          <b>Required activity</b>
          <p>{required.length - missing} of {required.length} recorded</p>
          <small>{missing ? missing + ' missing' : 'All required events arrived.'}</small>
        </div>
        <div>
          <b>Outside scope</b>
          <p>{outside - extra} of {outside} correctly skipped</p>
          <small>{extra ? extra + ' recorded by mistake' : 'No unrelated events collected.'}</small>
        </div>
      </div>
      {issues ? (
        <div className="group no-print">
          <button className="secondary" aria-pressed={onlyIssues} onClick={() => filter(!onlyIssues)}>
            Mismatches only
          </button>
          <small role="status">Showing {onlyIssues ? issues : rows.length} of {rows.length} events</small>
        </div>
      ) : (
        <p className="muted">This batch matches the request. The diagnosis and future folder coverage are scored separately.</p>
      )}
      <div className={onlyIssues && issues ? 'ta-only-issues' : ''}>
        <Results rows={rows} target={target} />
      </div>
    </section>
  )
}

function AuditHandoff({ s, report }: { s: Shift; report: Report }) {
  const gap = s.baseline.find(row => row.event.eventID === s.draft.event)
  const excluded = report.results.find(row => !row.recorded)?.event
  const write = report.results.find(row => row.recorded && row.event.eventName === 'PutObject')?.event
  if (!gap || !excluded || !write) return null
  return (
    <HandoffPractice claims={[
      {
        statement: 'There were no other missing requests outside the supplied receipts.',
        verdict: 'Unknown',
        evidence: 'The original receipts establish the gap at ' + gap.event.eventID +
          '. Requests outside this evidence set need an independent source.',
      },
      {
        statement: 'The verification log includes the ' + excluded.eventName + ' request by ' +
          excluded.actor + ' (' + excluded.eventID + ').',
        verdict: 'Contradicted',
        evidence: 'The verification table includes every test request. The log omits ' +
          excluded.eventID + ' because it falls outside the approved scope.',
      },
      {
        statement: 'A new write by ' + write.actor + ' was recorded in this batch.',
        verdict: 'Supported',
        evidence: write.eventID + ' is a delivered PutObject event. The earlier gap at ' +
          gap.event.eventID + ' remains in the original evidence.',
      },
    ]} />
  )
}

function Debrief({ s }: { s: Shift }) {
  const report = s.report
  const previous = s.history[s.history.length - 2]
  if (!report)
    return (
      <div className="card pad">
        <h1>{s.needsReview || s.history.length ? 'Recheck needed' : 'No grade yet'}</h1>
        <p>Open Selectors and check your current draft to see a fresh verification batch.</p>
      </div>
    )
  const delta = report.score - (previous?.score ?? 0)
  return (
    <>
      <section className="ta-score">
        <div>
          <div className="paper-only paper-id">BlueDamLab · Attempt {s.attempt} · {s.desk}</div>
          <span className="eyebrow">TRAIL-001 · Local verification · {s.batchOffset ? 'Batch' : 'Check'} {s.batch ?? s.history.length}</span>
          <h1>{report.passed ? 'Audit coverage restored' : 'Review the gaps'}</h1>
          <p>
            {report.checked.slice(0, 19).replace('T', ' ')} UTC · {delivered(report.results).length} of 6 new
            events recorded
          </p>
          <button className="secondary ta-report no-print" onClick={() => download(s, 'report')}>
            <Download /> Download report
          </button>
        </div>
        <div>
          <strong>{report.score} / 100</strong>
          {previous && (
            <small>
              {delta > 0 ? '+' : ''}
              {delta} since {s.partialHistory ? 'last available check' : 'last check'}
            </small>
          )}
          <GradeReview report={report} />
        </div>
      </section>
      <CheckChanges scenario="trail-001" state={s} previous={previous} partial={s.partialHistory} />
      {report.passed && <AuditHandoff key={s.revision} s={s} report={report} />}
      <section className="card pad">
        <h2>Verification checks</h2>
        {report.checks.map((c, i) => (
          <div className="ta-check" key={c.name} {...reviewItem(c, 'audit-detail-' + i)}>
            {c.passed ? (
              <CircleCheck aria-label="Passed" />
            ) : (
              <CircleX className="ta-miss" aria-label="Failed" />
            )}
            <div>
              <b>{c.name}</b>
              <small id={'audit-detail-' + i}>{c.detail}</small>
            </div>
            <b>
              {c.points}/{c.max}
              {previous && previous.points[i] !== c.points && (
                <small>
                  {c.points > previous.points[i] ? 'Gained' : 'Lost'} {c.max}
                </small>
              )}
            </b>
          </div>
        ))}
      </section>
      <VerificationEvents key={s.revision} report={report} target={s.target} />
      <section className="card pad">
        <h2>Audit handoff · {s.desk}</h2>
        <p>
          {s.draft.event || 'No record selected'} · {s.causes[s.draft.cause] || 'No cause selected'}
        </p>
        <code>{s.draft.prefix || 'No object scope'}</code>
        <p>
          Enabled ·{' '}
          {controls
            .filter(([key]) => s.draft[key])
            .map(([, label]) => label)
            .join(', ') || 'None'}
        </p>
        <p>Grade history · {scoreLine(s.history)}</p>
        {s.partialHistory && <p>{historyWarning}</p>}
        <p>Historical gaps remain. Preserve the original receipts alongside the review log.</p>
        <details className="ta-delivered">
          <summary>Inspect the verification log ({delivered(report.results).length})</summary>
          <pre>
            {delivered(report.results)
              .map((item) => JSON.stringify(item))
              .join('\n') || 'Empty log · No events were delivered.'}
          </pre>
        </details>
        <div className="group ta-download">
          <button className="secondary" onClick={() => download(s, 'journal')}>
            Export log (.jsonl)
          </button>
          <button className="secondary" onClick={() => window.print()}>
            <Printer /> Print report
          </button>
        </div>
        <small>
          Use Download report beside your score for the full JSON. Compare it offline with{' '}
          <code>python lab.py review "report.json" --compare</code> using your actual filename.
          The log contains only delivered verification events.
        </small>
        <VerifyReport snapshot={snapshot(s)} />
      </section>
    </>
  )
}

export function Trail() {
  const [s, set] = useState<Shift>()
  const [page, change] = useState(0)
  const [pending, wait] = useState(false)
  const [busy, lock] = useState(false)
  const [error, fail] = useState('')
  const menu = useIncidentMenu()
  const guide = useRef<HTMLDialogElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const [repeat, chooseRepeat] = useState(false)
  const saved = useRef<Shift | null>(null)
  const queue = useRef(Promise.resolve())
  const version = useRef(0)
  const failed = useRef(false)
  const reloading = useRef(false)
  useEffect(() => {
    request<Shift>('trail')
      .then((data) => {
        saved.current = data
        set(data)
        change(initialStep(trailKey(data), 'trail-001', data))
      })
      .catch(() => fail('Could not open the audit workspace. Check the local server and reload.'))
  }, [])
  useEffect(() => {
    if (!s || (!pending && !error)) return
    const warn = (e: BeforeUnloadEvent) => {
      if (reloading.current) return
      e.preventDefault()
      e.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [pending, error, !!s])
  function go(step: number, next = s) {
    change(step)
    try {
      if (next) visitStorage().setItem(trailKey(next), String(step))
    } catch {
      /* Optional visit state */
    }
    menu.goToStep()
  }
  function submit(action: 'save' | 'grade' | 'restart', draft: Draft | null) {
    if (!s || busy || failed.current) return
    const ticket = ++version.current
    const backup = action === 'save' && draft
      ? checkpoint('trail-001', saved.current || s, { action, draft }) : undefined
    wait(true)
    if (action !== 'save') lock(true)
    else if (draft) set({ ...s, draft, report: null })
    queue.current = queue.current
      .then(async () => {
        if (!saved.current || failed.current) return
        const { attempt, revision } = saved.current
        const writing = action === 'grade' ? checkpoint('trail-001', saved.current, { action, draft: draft ?? undefined }) : backup
        const next = await request<Shift>('trail', {
          action, attempt, revision, draft, sameShift: action === 'restart' && repeat || undefined,
        })
        confirmed(writing, next)
        saved.current = next
        if (ticket === version.current) {
          set(next)
          if (action !== 'save') go(action === 'grade' ? 3 : 0, next)
        }
      })
      .catch((e) => {
        failed.current = true
        fail(writeError(e))
      })
      .finally(() => {
        if (ticket === version.current) {
          wait(false)
          lock(false)
        }
      })
  }
  function confirmRestart() {
    chooseRepeat(false)
    menu.showDialog(dialog.current)
  }
  const grade = useGradeWatch('trail', page === 3 && !pending && !error ? s : undefined)
  if (!s) return error ? <WorkspaceUnavailable /> : <main role="status">Opening the audit workspace…</main>
  const edit = (patch: Partial<Draft>) => submit('save', { ...s.draft, ...patch })
  const next = ['Review evidence', 'Edit selectors', 'Check coverage', 'Review selectors'][page]
  return (
    <div className="shell ta">
      <IncidentMenu menu={menu} busy={pending}>
        <div className="aside-case">
          <span>Step {page + 1} of 4 · Easy</span>
          <b>TRAIL-001</b>
          <div>The Missing Audit Trail</div>
        </div>
        <nav aria-label="Audit workflow">
          {steps.map((name, index) => {
            const Icon = icons[index]
            return (
              <button
                key={name}
                disabled={busy || grade.blocked}
                aria-current={page === index ? 'step' : undefined}
                onClick={() => go(index)}
              >
                <Icon />
                {name}
                {index === 3 && s.report && !grade.blocked && <span className="count">{s.report.score}</span>}
              </button>
            )
          })}
        </nav>
        <div className="aside-base">
          <button {...menu.dialogButton(() => menu.showDialog(guide.current))}>
            <CircleHelp /> Practice guide
          </button>
          <button disabled={pending || !!error || grade.blocked} {...menu.dialogButton(confirmRestart)}>
            <RotateCcw /> Restart lab
          </button>
          <div className="local">
            <Monitor />
            <div>
              <b>{isDemo ? 'Offline demo' : 'Local practice'}</b>
              <small>Attempt {s.attempt} · Offline</small>
            </div>
            <i />
          </div>
        </div>
      </IncidentMenu>
      <div className="workspace" inert={menu.open}>
        <header>
          <div className="crumb">
            {menu.button}
            <BookOpen />
            <button disabled={busy || grade.blocked} onClick={() => go(0)}>
              TRAIL-001
            </button>{' '}
            / <strong>{steps[page]}</strong>
          </div>
          <div className="saved" role="status">
            {error || grade.blocked ? <X /> : <Check />}
            {grade.blocked ? 'Reload needed' : error ? 'Unsaved' : pending ? 'Saving…' : isDemo ? 'Temporary demo' : 'Saved locally'}
          </div>
        </header>
        <main id="main" tabIndex={-1} {...stepLabel('TRAIL-001', steps[page], page === 3 && !!s.report && !grade.blocked)}>
          {grade.notice}
          {page === 3 && !grade.blocked && <ReopenedReport scenario="trail-001" state={s} />}
          <Interrupted key={'backup-' + s.attempt} scenario="trail-001" state={s} causes={s.causes}
            reviewWork={page === 2 ? undefined : () => go(2)}
            blocked={pending || busy || !!error || grade.blocked} viewGrade={() => go(3)} />
          {error && (
            <div role="alert" className="notice">
              {error}
              <button className="secondary" onClick={() => download(s, 'draft')}>
                Download draft
              </button>
              <ReloadWorkspace path="trail" className="secondary" beforeReload={() => { reloading.current = true }} />
            </div>
          )}
          <fieldset hidden={grade.blocked} key={page} className="screen" disabled={busy || !!error}>
            {page === 0 ? (
              <Briefing s={s} />
            ) : page === 1 ? (
              <Evidence s={s} edit={edit} />
            ) : page === 2 ? (
              <Selectors s={s} edit={edit} pending={pending} />
            ) : (
              <Debrief s={s} />
            )}
            <div className={page === 0 ? 'row ta-actions dock' : 'row ta-actions'}>
              {page > 0 && page < 3 ? (
                <button className="secondary" onClick={() => go(page - 1)}>
                  <ArrowLeft />
                  {steps[page - 1]}
                </button>
              ) : page === 3 ? (
                <button className="secondary" onClick={() => go(1)}>
                  Review evidence
                </button>
              ) : (
                <small>Attempt {s.attempt} · Fictional records</small>
              )}
              <button
                className="primary"
                onClick={() => (page === 2 ? submit('grade', s.draft) : go(page === 3 ? 2 : page + 1))}
              >
                {next}
                <ArrowRight />
              </button>
            </div>
          </fieldset>
        </main>
      </div>
      <TrailGuide dialog={guide} page={page} />
      <dialog ref={dialog} aria-labelledby="ta-dialog">
        <div className="row">
          <h2 id="ta-dialog">Restart this lab?</h2>
          <button aria-label="Close dialog" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </div>
        <p>{restartNotice()}</p>
        <RestartChoice incident="trail" repeat={repeat} choose={chooseRepeat} />
        <div className="group">
          <button className="secondary" onClick={() => dialog.current?.close()}>
            Cancel
          </button>
          <button
            className="primary"
            onClick={() => {
              dialog.current?.close()
              submit('restart', null)
            }}
          >
            Start new attempt
          </button>
        </div>
      </dialog>
    </div>
  )
}
