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
  Menu,
  Monitor,
  Printer,
  RotateCcw,
  ScanSearch,
  X,
} from 'lucide-react'
import { Brand } from './Brand'
import { request } from './model'
import { isDemo, scopedKey, visitStorage } from './visitStorage'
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
  attempt: number
  revision: number
  desk: string
  target: string
  starter: Rule
  draft: Draft
  causes: Record<string, string>
  baseline: Row[]
  preview: Row[]
  history: { checked: string; score: number; points: number[] }[]
  report: Report | null
}
const steps = ['Briefing', 'Evidence', 'Selectors', 'Debrief']
const icons = [FileText, ScanSearch, ListFilter, ClipboardCheck]
export const trailKey = (s: Pick<Shift, 'attempt' | 'seed'>) =>
  scopedKey('trail-001/' + s.seed + '/' + s.attempt)
const delivered = (rows: Row[]) => rows.filter((r) => r.recorded).map((r) => r.event)
const result = (recorded: boolean) => (recorded ? 'Recorded' : 'Skipped')

function snapshot(s: Shift) {
  return { schema: 'bluedamlab.trail.v1', scenario: 'trail-001', mode: 'local', ...s }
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
    s.history.length +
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
                <code>{e.resourceARN}</code>
              </span>
              <span className="ta-tag">{result(recorded)}</span>
            </label>
          ))}
        </fieldset>
        <small>Selected record · {s.draft.event || 'None yet'}</small>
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

function Results({ rows, baseline }: { rows: Row[]; baseline?: Row[] }) {
  return (
    <div className="ta-results">
      {rows.map((r, index) => {
        const e = r.event
        const was = baseline?.[index].recorded
        return (
          <div className="ta-record" key={e.eventID}>
            <div>
              <b>
                {e.eventID} · {e.eventName}
              </b>
              <code>{e.resourceARN}</code>
            </div>
            <span>
              {was !== undefined ? result(was) + ' → ' : 'Expected ' + result(!!r.expected) + ' · '}
              <b className={was === undefined && r.expected !== r.recorded ? 'ta-miss' : ''}>
                {result(r.recorded)}
              </b>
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
  return (
    <>
      <div>
        <h1>Repair the selector</h1>
        <p>
          Keep management changes visible. Limit S3 data events to the approved folder. Each edit replays the
          original receipts locally.
        </p>
      </div>
      <Scope s={s} />
      <div className="ta-grid ta-editor">
        <section className="card pad">
          <div className="row">
            <h2>Draft selector</h2>
            <button className="secondary" onClick={() => edit(s.starter)}>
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
              onChange={(e) => edit({ prefix: e.currentTarget.value.replace(/[\r\n\t]/g, '') })}
            />
          </label>
          <small>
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
          <Results rows={s.preview} baseline={s.baseline} />
        </section>
      </div>
      <div className="ta-note">
        {s.draft.event && s.draft.cause ? 'Diagnosis saved' : 'Diagnosis incomplete'} ·{' '}
        {s.draft.event || 'No record selected'} · {s.causes[s.draft.cause] || 'No cause selected'}
        <p>Checking runs six new operations against your draft. You can retry after reading the results.</p>
      </div>
    </>
  )
}

function VerifyReport({ s }: { s: Shift }) {
  const [message, update] = useState('')
  const check = useRef(0)
  async function verify(file?: File) {
    const id = ++check.current
    if (!file) return update('')
    const expected = JSON.stringify(snapshot(s), null, 2)
    try {
      const matches = file.size === new Blob([expected]).size && (await file.text()) === expected
      if (id === check.current)
        update(
          matches
            ? 'Saved report verified against this grade.'
            : 'This file does not match the current grade. Choose the original JSON from this check.',
        )
    } catch {
      if (id === check.current) update('Could not read the file. Choose the completed download.')
    }
  }
  return (
    <details className="ta-verify">
      <summary>Verify a downloaded report</summary>
      <p>Compare a saved JSON file with this check in your browser. Your file stays on this device.</p>
      <input
        type="file"
        aria-label="Verify saved report"
        accept=".json,application/json"
        onChange={(e) => verify(e.currentTarget.files?.[0])}
      />
      <small role="status">{message}</small>
    </details>
  )
}

function Debrief({ s }: { s: Shift }) {
  const report = s.report
  const previous = s.history[s.history.length - 2]
  if (!report)
    return (
      <div className="card pad">
        <h1>{s.history.length ? 'Recheck needed' : 'No grade yet'}</h1>
        <p>Open Selectors and check your current draft to see a fresh verification batch.</p>
      </div>
    )
  const delta = report.score - (previous?.score ?? 0)
  return (
    <>
      <section className="ta-score">
        <div>
          <span className="eyebrow">TRAIL-001 · Local verification · Check {s.history.length}</span>
          <h1>{report.passed ? 'Audit coverage restored' : 'Review the gaps'}</h1>
          <p>
            {report.checked.slice(0, 19).replace('T', ' ')} UTC · {delivered(report.results).length} of 6 new
            events recorded
          </p>
        </div>
        <div>
          <strong>{report.score} / 100</strong>
          {previous && (
            <small>
              {delta > 0 ? '+' : ''}
              {delta} since last check
            </small>
          )}
        </div>
      </section>
      <section className="card pad">
        <h2>Verification checks</h2>
        {report.checks.map((c, i) => (
          <div className="ta-check" key={c.name}>
            {c.passed ? (
              <CircleCheck aria-label="Passed" />
            ) : (
              <CircleX className="ta-miss" aria-label="Failed" />
            )}
            <div>
              <b>{c.name}</b>
              <small>{c.detail}</small>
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
      <section className="card pad">
        <h2>Next batch · expected and observed</h2>
        <Results rows={report.results} />
      </section>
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
        <p>Grade history · {s.history.map((h) => h.score).join(' → ')}</p>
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
          <button className="primary" onClick={() => download(s, 'report')}>
            <Download /> Download report
          </button>
          <button className="secondary" onClick={() => download(s, 'journal')}>
            Export log (.jsonl)
          </button>
          <button className="secondary" onClick={() => window.print()}>
            <Printer /> Print report
          </button>
        </div>
        <small>
          Regrade the JSON offline with <code>python lab.py review report.json</code> using your actual
          filename. The log contains only delivered verification events.
        </small>
        <VerifyReport s={s} />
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
  const [mobile, toggle] = useState(false)
  const [help, show] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const saved = useRef<Shift | null>(null)
  const queue = useRef(Promise.resolve())
  const version = useRef(0)
  const failed = useRef(false)
  const reloading = useRef(false)
  const menu = useRef<HTMLElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    request<Shift>('trail')
      .then((data) => {
        saved.current = data
        set(data)
        try {
          const step = Number(visitStorage().getItem(trailKey(data)))
          if ([1, 2, 3].includes(step)) change(step)
        } catch {
          /* The SQLite attempt remains available. */
        }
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
  useEffect(() => {
    if (!mobile) return
    menu.current?.querySelector('button')?.focus()
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        toggle(false)
        requestAnimationFrame(() => trigger.current?.focus())
      }
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [mobile])
  function go(step: number, next = s) {
    toggle(false)
    change(step)
    window.scrollTo(0, 0)
    try {
      if (next) visitStorage().setItem(trailKey(next), String(step))
    } catch {
      /* Optional visit state */
    }
    requestAnimationFrame(() => document.getElementById('main')?.focus({ preventScroll: true }))
  }
  function submit(action: 'save' | 'grade' | 'restart', draft: Draft | null) {
    if (!s || busy || failed.current) return
    const ticket = ++version.current
    wait(true)
    if (action !== 'save') lock(true)
    else if (draft) set({ ...s, draft, report: null })
    queue.current = queue.current
      .then(async () => {
        if (!saved.current || failed.current) return
        const { attempt, revision } = saved.current
        const next = await request<Shift>('trail', { action, attempt, revision, draft })
        saved.current = next
        if (ticket === version.current) {
          set(next)
          if (action !== 'save') go(action === 'grade' ? 3 : 0, next)
        }
      })
      .catch((e) => {
        failed.current = true
        fail(e instanceof Error ? e.message : 'Could not save the current draft.')
      })
      .finally(() => {
        if (ticket === version.current) {
          wait(false)
          lock(false)
        }
      })
  }
  function popup(guide: boolean) {
    toggle(false)
    show(guide)
    requestAnimationFrame(() => dialog.current?.showModal())
  }
  if (!s)
    return (
      <main>
        {error ? (
          <div role="alert">
            {error}{' '}
            <button className="secondary" onClick={() => location.reload()}>
              Reload
            </button>
          </div>
        ) : (
          <p role="status">Opening the audit workspace…</p>
        )}
      </main>
    )
  const edit = (patch: Partial<Draft>) => submit('save', { ...s.draft, ...patch })
  const next = ['Review evidence', 'Edit selectors', 'Check coverage', 'Review selectors'][page]
  return (
    <div className="shell ta">
      <a className="skip" href="#main">
        Skip to case
      </a>
      {mobile && <button className="backdrop" aria-label="Dismiss menu" onClick={() => toggle(false)} />}
      <aside ref={menu} className={mobile ? 'visible' : ''}>
        <Brand
          busy={pending}
          close={() => {
            toggle(false)
            requestAnimationFrame(() => trigger.current?.focus())
          }}
        />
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
                disabled={busy}
                aria-current={page === index ? 'step' : undefined}
                onClick={() => go(index)}
              >
                <Icon />
                {name}
                {index === 3 && s.report && <span className="count">{s.report.score}</span>}
              </button>
            )
          })}
        </nav>
        <div className="aside-base">
          <button onClick={() => popup(true)}>
            <CircleHelp /> Practice guide
          </button>
          <button disabled={pending || !!error} onClick={() => popup(false)}>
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
      </aside>
      <div className="workspace" inert={mobile}>
        <header>
          <div className="crumb">
            <button className="mobile" aria-label="Open menu" ref={trigger} onClick={() => toggle(true)}>
              <Menu />
            </button>
            <BookOpen />
            <button disabled={busy} onClick={() => go(0)}>
              TRAIL-001
            </button>{' '}
            / <strong>{steps[page]}</strong>
          </div>
          <div className="saved" role="status">
            {error ? <X /> : <Check />}
            {error ? 'Unsaved' : pending ? 'Saving…' : isDemo ? 'Temporary demo' : 'Saved locally'}
          </div>
        </header>
        <main id="main" tabIndex={-1}>
          {error && (
            <div role="alert" className="notice">
              {error}
              <button className="secondary" onClick={() => download(s, 'draft')}>
                Download draft
              </button>
              <button
                className="secondary"
                onClick={() => {
                  reloading.current = true
                  location.reload()
                }}
              >
                Reload
              </button>
            </div>
          )}
          <fieldset key={page} className="screen" disabled={busy || !!error}>
            {page === 0 ? (
              <Briefing s={s} />
            ) : page === 1 ? (
              <Evidence s={s} edit={edit} />
            ) : page === 2 ? (
              <Selectors s={s} edit={edit} pending={pending} />
            ) : (
              <Debrief s={s} />
            )}
            <div className="row ta-actions">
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
      <dialog ref={dialog} aria-labelledby="ta-dialog">
        <div className="row">
          <h2 id="ta-dialog">{help ? 'Audit practice guide' : 'Start a fresh shift?'}</h2>
          <button aria-label="Close dialog" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </div>
        {help ? (
          <>
            <p>
              Identify the first missing required record and the cause for 20 points. Keep management writes
              and production reads and writes for 40 points. Exclude both neighbors and cover future keys for
              40 points.
            </p>
            <p>
              CloudTrail management events describe control changes. S3 object activity requires data event
              selection. This simplified local model makes no AWS calls.
            </p>
          </>
        ) : (
          <p>
            Download the current report first. A new shift will open with different settings and blank
            findings. Your other incidents are unaffected.
          </p>
        )}
        <div className="group">
          <button className="secondary" onClick={() => dialog.current?.close()}>
            {help ? 'Close' : 'Cancel'}
          </button>
          {!help && (
            <button
              className="primary"
              onClick={() => {
                dialog.current?.close()
                submit('restart', null)
              }}
            >
              Start new attempt
            </button>
          )}
        </div>
      </dialog>
    </div>
  )
}
