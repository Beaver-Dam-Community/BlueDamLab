import { initialStep, isDemo, workspaceKey, visitStorage } from './visitStorage'
import { ReopenedReport } from './ReopenedReport'
import { RestartChoice, restartNotice } from './RestartChoice'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { checkpoint, confirmed, Interrupted, ReloadWorkspace, WorkspaceUnavailable, writeError } from './Interrupted'
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronRight,
  Files,
  FileSearch,
  ClipboardCheck,
  Layers,
  Database,
  Monitor,
  RotateCcw,
  CheckCircle2,
  CircleAlert,
  CircleHelp,
  ReceiptText,
  History,
  LockKeyhole,
  ShieldCheck,
  Copy,
} from 'lucide-react'
import { IncidentMenu, useIncidentMenu } from './IncidentMenu'
import { CheckChanges } from './CheckChanges'
import { HandoffPractice } from './HandoffPractice'
import { GradeReview, reviewItem, stepLabel } from './GradeReview'
import { useGradeWatch } from './GradeWatch'
import { request } from './model'
import { changedSinceGrade, RecoveryReview, RecoveryLessons, type Inventory } from './RecoveryReview'
import { ConsoleRecovery, SetupTimer, EndLab, ResumeGuide, useSetupSeconds } from './RecoveryConsole'
import { RecoveryGuide } from './RecoveryGuide'
import { IncidentTimeline, fields as cols } from './IncidentTimeline'
import { ReportDownload, ExportStatus, useReportExport, type Export } from './RecoveryExport'
import type { Format } from './recoveryReport'
import { historyWarning, lastCheck, scoreLine, type ScoreRecord } from './scoreHistory'
import './recovery.css'

type Fields = { release: string; dock: string; crates: number; seal: string }
type Revision = { ref: string; content: Fields; version: string }
type Result = {
  score: number
  passed: boolean
  checked: string
  evidence?: { event: string; choice: string }
  inventory?: Inventory
  versions: number
  current: string
  markers: number
  checks: { name: string; passed: boolean; points: number; max: number; detail: string }[]
}
export type Session = {
  replay?: { seed: number; copies: number[]; removed: string[]; choice: string; event: string }
  revision: number
  attempt: number
  mode: 'aws' | 'local'
  verifiedAccount?: string
  observation?: Inventory
  receipt: Fields
  signed: string
  events: [string, string, string, string, string][]
  choice: string
  event: string
  versions: Revision[]
  objects?: { version: string; current: boolean; content: Fields; sibling?: boolean }[]
  env: {
    phase: string
    message?: string
    bucket?: string
    region?: string
    account?: string
    readyAt?: number
    ended?: string
    cleanup?: { versions: number; markers: number }
  }
  report: Result | null
  needsReview?: boolean
  partialHistory?: boolean
  history: (ScoreRecord & { points?: Record<string, number> })[]
}
const steps = ['Briefing', 'Evidence', 'Recovery', 'Debrief']
export const recoveryKey = (mode: string, attempt: number, workspace?: string) =>
  workspaceKey('s3-003/' + mode + '/' + attempt, workspace)
const icons = [Files, FileSearch, Layers, ClipboardCheck]
const stamp = (x: string) => x.slice(0, 19).replace('T', ' ') + ' UTC'
export type Act = (action: string, value?: string, target?: number, source?: HTMLButtonElement) => Promise<void>
export type Confirm = (action: string, value?: string) => void
function Receipt({ receipt, signed }: Pick<Session, 'receipt' | 'signed'>) {
  return (
    <section className="rr-receipt">
      <div className="row">
        <h2>
          <ReceiptText />
          Signed receipt
        </h2>
        <code>RC-204</code>
      </div>
      <small>{signed} UTC · Lena Park · Records lead</small>
      <dl>
        {cols.map((k) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{receipt[k]}</dd>
          </div>
        ))}
      </dl>
      <div className="rr-stamp">
        <ShieldCheck />
        Approved for dispatch
      </div>
    </section>
  )
}
function Intro({ s, act, ask }: { s: Session; act: Act; ask: Confirm }) {
  return (
    <>
      <div className="heading">
        <div className="kicker">
          <span className="level">Easy</span>
          <span>Data recovery</span>
          <i /> Amazon S3
        </div>
        <h1>The Last Approved Register</h1>
        <p>Northline Dispatch · Release operations · 18 November 2026</p>
      </div>
      {s.mode === 'aws' && s.env.phase === 'idle' && <ConsoleRecovery s={s} act={act} ask={ask} />}
      <div className="card rr-intro">
        <div>
          <div className="eyebrow">INC-1043 · 08:57 UTC</div>
          <h2>Which register can we ship against?</h2>
          <p>
            The access team closed the temporary write permissions. The dispatch register still disagrees with
            the signed receipt. Dispatch has paused the shipment until the records agree.
          </p>
          <p>
            Restore the approved file as a new current version. Keep every original available for review and
            leave the status feed online.
          </p>
          <small>
            {s.mode === 'local'
              ? 'No IAM-001 prerequisite. Copies and removals affect only this local attempt.'
              : s.env.phase === 'deleted'
                ? 'Training bucket removed. Restart the lab to begin another incident.'
                : 'Live mode. Manage your training bucket in Recovery. End the lab when finished.'}
          </small>
        </div>
        <Receipt receipt={s.receipt} signed={s.signed} />
      </div>
      <section className="card pad rr-plan">
        <h2>
          <History />
          Recovery plan
        </h2>
        <ol>
          {[
            ['Trace the change', 'Match an S3 save to the affected register.'],
            ['Restore a version', 'Compare all fields with the receipt. Preserve the originals.'],
            ['Verify service', 'Test the ordinary reader and confirm that status.json is unchanged.'],
          ].map(([title, body], i) => (
            <li key={title}>
              <span>0{i + 1}</span>
              <b>{title}</b>
              <small>{body}</small>
            </li>
          ))}
        </ol>
      </section>
    </>
  )
}
function Evidence({ s, act }: { s: Session; act: Act }) {
  return (
    <>
      <div className="heading">
        <h1>Trace the discrepancy</h1>
        <p>
          All times are UTC. These synthetic CloudTrail records describe completed PutObject requests. The
          signed receipt was issued at {s.signed}. Find the first register save after approval that differs
          from the receipt. A later edit can carry the error forward.
        </p>
      </div>
      <IncidentTimeline s={s} act={act} />
      <div className="rr-compare">
        <Receipt receipt={s.receipt} signed={s.signed} />
        <section className="card pad">
          <h2>
            <Layers />
            Choose a recovery source
          </h2>
          <small>Match every field. Revision IDs identify files. Use event times to order them.</small>
          {s.versions.map((v) => (
            <button
              key={v.ref}
              className="rr-version"
              disabled={s.env.phase === 'deleted'}
              aria-pressed={s.choice === v.ref}
              onClick={e => act('choose', v.ref, undefined, e.currentTarget)}
            >
              <b>{v.ref}</b>
              <span>
                {cols.map((k) => (
                  <span key={k}>
                    <small>{k}</small>
                    {v.content[k]}
                  </span>
                ))}
              </span>
              {s.choice === v.ref ? <Check /> : <span />}
            </button>
          ))}
        </section>
      </div>
      <details className="card pad">
        <summary>Investigation hint</summary>
        <p>
          A related file was saved during the same shift. Check the key, time and actor separately. A matching
          seal alone cannot establish the quantity or destination.
        </p>
      </details>
    </>
  )
}
function LocalRecovery({ s, ask, act }: { s: Session; ask: Confirm; act: Act }) {
  return (
    <section className="card pad rr-files">
      <h2>
        <Database />
        Training bucket
      </h2>
      <small>Local simulation · Versioning enabled · Latest first</small>
      {s.objects?.map((v) => (
        <div key={v.version} className="rr-file">
          <div>
            <b>{v.sibling ? 'status.json' : 'register.json'}</b>
            {v.current && <span className="level">Current</span>}
            <code>{v.version}</code>
          </div>
          {v.sibling ? (
            <span className="good">Dispatch online</span>
          ) : (
            <small>
              {v.content.dock} dock · {v.content.crates} crates · {v.content.seal}
            </small>
          )}
          {v.sibling ? (
            <LockKeyhole />
          ) : (
            <div className="rr-file-actions">
              <button
                className="secondary"
                aria-label={'Copy ' + v.version + ' as current'}
                onClick={e => act('copy', v.version, undefined, e.currentTarget)}
              >
                <Copy />
                Copy as current
              </button>
              <button
                className="link"
                aria-label={'Remove ' + v.version}
                onClick={() => ask('remove', v.version)}
              >
                Remove
              </button>
            </div>
          )}
        </div>
      ))}
      {s.objects?.length === 1 && <p className="bad">No register versions remain. Start a new attempt.</p>}
      <p className="muted">
        Copy creates a new current version. Removal permanently discards a version in this local simulation.
        The incident evidence remains a historical record.
      </p>
    </section>
  )
}
function RegisterHandoff({ s }: { s: Session }) {
  const inventory = s.report?.inventory
  const original = s.versions.find(version => version.ref === s.choice)
  const save = s.events.find(([id]) => id === s.event)
  if (!inventory || !original || !save) return null
  return (
    <HandoffPractice claims={[
      {
        statement: 'Dispatch must request version ' + original.version + ' by ID to get the approved register.',
        verdict: 'Contradicted',
        evidence: 'A read without a version ID returns ' + inventory.current +
          '. Its contents match the ' + s.signed + ' UTC receipt.',
      },
      {
        statement: 'The first conflicting save is still available for investigation.',
        verdict: 'Supported',
        evidence: save[0] + ' wrote ' + save[4] + '. The final inventory still contains all ' +
          inventory.intact.length + ' originals with their original contents.',
      },
      {
        statement: 'The writer knew the register was incorrect when they saved ' + save[4] + '.',
        verdict: 'Unknown',
        evidence: 'The save at ' + save[1] + ' UTC identifies the writer and the version. Intent needs separate evidence.',
      },
    ]} />
  )
}

function Debrief({ s, act, ask, start }: { s: Session; act: Act; ask: Confirm; start: Export }) {
  const r = s.report
  const previous = s.history.at(-2)
  const number = lastCheck(s.history)
  const delta = r && previous ? r.score - previous.score : 0
  const stale = !!changedSinceGrade(s)
  const finished = s.mode === 'aws' && r?.passed && !stale
  return (
    <>
      <div className="heading rr-debrief">
        {r && (
          <div className="paper-only paper-id">
            BlueDamLab · S3-003 · Attempt {s.attempt} · {number === null ? 'Revision ' + s.revision : 'Check ' + number}
          </div>
        )}
        <h1>Recovery debrief</h1>
        <p>
          {r
            ? (s.mode === 'aws' ? 'AWS snapshot' : 'Local snapshot') + ' · ' + stamp(r.checked)
            : s.needsReview
              ? 'Review the current version and choose Check recovery to record a fresh result.'
              : 'Check the current register to see a result.'}
        </p>
      </div>
      {r && (
        <>
          <div className="rr-result">
            <div>
              <strong>
                {r.score} <small>/ 100</small>
              </strong>
              <h2>
                {stale
                  ? 'Previous grade · bucket changed'
                  : r.passed
                    ? 'Recovery verified'
                    : 'Review the failed checks'}
              </h2>
              {previous && (
                <small className="rr-score-change">
                  {s.partialHistory ? 'Last available check' : 'Previous check'} · {previous.score} → {r.score} ({delta > 0 ? '+' : ''}
                  {delta})
                </small>
              )}
              <GradeReview report={r} aws={s.mode === 'aws'} stale={stale} />
            </div>
            <div>
              <b>
                {r.versions} register versions · {r.markers} delete markers
              </b>
              <small>Current · {r.current || 'Missing'}</small>
            </div>
          </div>
          <EndLab s={s} ask={ask} />
          {s.mode === 'local' && (
            <CheckChanges scenario="s3-003" state={s} previous={previous} partial={s.partialHistory} />
          )}
          {s.mode === 'local' && r.passed && !stale && <RegisterHandoff key={s.revision} s={s} />}
          <section className="card pad rr-decisions">
            {previous && !previous.points && (
              <small className="rr-legacy">Only the total was saved for the previous check.</small>
            )}
            {r.checks.map((c, i) => {
              const before = previous?.points?.[c.name]
              const change = before === undefined ? 0 : c.points - before
              const detail = 'recovery-detail-' + i
              return (
                <div
                  key={c.name}
                  className={change > 0 ? 'rr-gain' : change < 0 ? 'rr-loss' : ''}
                  {...reviewItem(c, detail, stale)}
                >
                  {c.passed ? <CheckCircle2 className="good" /> : <CircleAlert className="bad" />}
                  <div>
                    <b>{c.name}</b>
                    {change !== 0 && (
                      <span className="rr-points">
                        {before} → {c.points} pts
                      </span>
                    )}
                    <small id={detail}>{c.detail}</small>
                  </div>
                  <code>
                    {c.points}/{c.max}
                  </code>
                </div>
              )
            })}
          </section>
          <RecoveryLessons s={s} />
          {(!finished || s.env.phase === 'ready') && <ReportDownload s={s} start={start} />}
        </>
      )}
      {!r && <EndLab s={s} ask={ask} />}
      <RecoveryReview s={s} act={act} debrief />
      {r && s.mode === 'local' && (
        <p className="no-print">
          Recheck a downloaded JSON report with <code>python lab.py review report.json</code>.
          Use your file name. Replay rebuilds the versions and scores all seven checks offline.
        </p>
      )}
      {s.partialHistory && <p>{historyWarning}</p>}
      {s.history.length > 0 && (
        <details className="card pad rr-history">
          <summary>Check history · {scoreLine(s.history)}</summary>
          {s.history.map((h, i) => (
            <small key={i}>
              {h.number ? 'Check ' + h.number + ' · ' : ''}{stamp(h.checked)} · {h.score}/100
            </small>
          ))}
        </details>
      )}
    </>
  )
}
export function Recovery() {
  const [s, set] = useState<Session>()
  const [page, change] = useState(0)
  const menu = useIncidentMenu()
  const [error, fail] = useState('')
  const [busy, wait] = useState(false)
  const [copyNotice, announceCopy] = useState('')
  const returnFocus = useRef<HTMLButtonElement | null>(null)
  useLayoutEffect(() => {
    // Disabling the fieldset during an in-place save can blur the button.
    // Never take focus back from someone who has already moved elsewhere.
    if (busy) return
    const button = returnFocus.current
    returnFocus.current = null
    if (button?.isConnected && !error && document.activeElement === document.body) {
      button.focus()
    }
  }, [busy, error, s?.revision])
  const seconds = useSetupSeconds(s?.env.phase === 'warming' ? s.env.readyAt : undefined)
  const [pending, prepare] = useState({ action: '', value: '' })
  const [exportOnEnd, setExportOnEnd] = useState(false)
  const [format, setFormat] = useState<Format>('json')
  const { start, current } = useReportExport(s)
  const [resuming, resume] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const guide = useRef<HTMLDialogElement>(null)
  const [repeat, chooseRepeat] = useState(false)
  const key = (x: Session) => recoveryKey(x.mode, x.attempt)
  useEffect(() => {
    request<Session>('recovery')
      .then((data) => {
        set(data)
        resume(data.mode === 'aws' && ['ready', 'warming'].includes(data.env.phase))
        change(initialStep(key(data), 's3-003', data))
      })
      .catch(() => fail('Could not open the recovery workspace.'))
  }, [])
  useEffect(() => {
    if (s?.mode !== 'aws' || !['warming', 'ready'].includes(s.env.phase)) return
    let hiddenAt = 0
    const check = () => {
      if (document.hidden) hiddenAt = Date.now()
      else if (hiddenAt && Date.now() - hiddenAt >= 15 * 60_000) {
        set((current) => current && { ...current, verifiedAccount: undefined })
        resume(true)
      }
    }
    document.addEventListener('visibilitychange', check)
    return () => document.removeEventListener('visibilitychange', check)
  }, [s?.mode, s?.env.phase])
  function go(n: number, next = s) {
    change(n)
    menu.goToStep()
    try {
      if (next) visitStorage().setItem(key(next), String(n))
    } catch {}
  }
  const act: Act = async (action, value = '', target, source) => {
    if (!s || busy) return
    // Enter may activate a focused button without matching :focus-visible in Firefox.
    if (s.mode === 'local' && source && source === document.activeElement) {
      returnFocus.current = source
    }
    announceCopy('')
    wait(true)
    fail('')
    const backup = s.mode !== 'local' ? undefined : action === 'grade'
      ? checkpoint('s3-003', s, { action })
      : action === 'copy' || action === 'choose' || action === 'cite'
        ? checkpoint('s3-003', s, { action, value, copyNumber: action === 'copy' && s.replay ? s.replay.copies.length + 1 : undefined }) : undefined
    try {
      const next = await request<Session>('recovery', {
        action,
        value,
        sameShift: action === 'restart' && repeat || undefined,
        attempt: s.attempt,
        revision: s.revision,
      })
      confirmed(backup, next)
      if (action === 'copy' && next.mode === 'local' && next.observation?.current) {
        announceCopy('Copied ' + value + ' to ' + next.observation.current + '. Check recovery to verify the result.')
      }
      if (next.env.phase === 'idle' && s.verifiedAccount && (action === 'choose' || action === 'cite')) {
        next.verifiedAccount = s.verifiedAccount
      }
      if (action === 'preflight' && s.observation) next.observation = s.observation
      set(next)
      if (['refresh', 'grade', 'restart', 'end', 'seed'].includes(action)) resume(false)
      if (action === 'end' && next.env.phase === 'deleted') {
        go(next.report ? 3 : 2, next)
        if (exportOnEnd) start(next, format)
      }
      if (action === 'refresh') {
        requestAnimationFrame(() => document.querySelector('.rr-review')?.scrollIntoView({ block: 'start' }))
      }
      if (target !== undefined) go(target, next)
      else if (next.env.message) go(2, next)
    } catch (e) {
      if (s.mode === 'aws' && ['refresh', 'grade', 'preflight', 'seed', 'end'].includes(action)) resume(true)
      if (s.verifiedAccount || action === 'refresh')
        set({
          ...s,
          verifiedAccount: undefined,
          observation: action === 'refresh' ? undefined : s.observation,
        })
      fail(s.mode === 'local' ? writeError(e) : e instanceof Error ? e.message : 'Please retry.')
    } finally {
      wait(false)
    }
  }
  const ask: Confirm = (action, value = 'confirm') => {
    setFormat('json')
    setExportOnEnd(action === 'end' && !!s?.report && !changedSinceGrade(s))
    prepare({ action, value })
    chooseRepeat(false)
    menu.showDialog(dialog.current)
  }
  const issue = error && (
    <div className="notice" role="alert">
      {error}{' '}
      <ReloadWorkspace path="recovery" />
    </div>
  )
  const grade = useGradeWatch(
    'recovery',
    page === 3 && s?.mode === 'local' && !busy && !error ? s : undefined,
  )
  if (!s) return error ? <WorkspaceUnavailable /> : <main role="status">Opening recovery workspace…</main>
  const live = s.mode === 'aws',
    active = live && !['idle', 'deleted'].includes(s.env.phase)
  const finished = page === 3 && live && s.report?.passed && !changedSinceGrade(s)
  const removingOriginal = s.versions.some(v => v.version === pending.value)
  const removingCurrent = s.observation?.current === pending.value
  const confirm: Record<string, string[]> = {
    remove: [
      'Remove this local version?',
      pending.value + (removingOriginal
        ? ' is an original. Removing it prevents a full score in this attempt, even if you copy the same contents again.'
        : ' is a simulated copy. Removing it leaves the original version IDs unchanged.') +
        (removingCurrent ? ' This is the current version. The next read will use the previous available version, if any.' : ''),
      'Remove version',
    ],
    restart: [
      'Restart this lab?',
      s.mode === 'local'
        ? restartNotice()
        : 'A new receipt and blank findings will open. Download your current report first.',
      'Start new attempt',
    ],
    deploy: [
      'Create a training bucket?',
      'Create a versioned S3 bucket in training account ' +
        s.verifiedAccount +
        ' in ' +
        s.env.region +
        '. Charges may apply until you end the lab.',
      'Create bucket',
    ],
    end: [
      'End this S3 lab?',
      'Delete the training versions and bucket ' +
        s.env.bucket +
        '. This cannot be undone. Grade history stays in this workspace.',
      exportOnEnd ? 'Delete bucket and download' : 'Delete training bucket',
    ],
  }
  const prompts = confirm[pending.action]
  const next =
    page === 0
      ? 'Review evidence'
      : page === 1
        ? 'Open recovery'
        : page === 2
          ? 'Check recovery'
          : 'Review recovery'
  return (
    <div className="shell rr">
      <IncidentMenu menu={menu} busy={busy}>
        <div className="aside-case">
          <span>Step {page + 1} of 4 · Easy</span>
          <b>S3-003</b>
          <div>The Last Approved Register</div>
        </div>
        <nav aria-label="Recovery workflow">
          {steps.map((title, i) => {
            const Icon = icons[i]
            return (
              <button
                key={i}
                aria-current={i === page ? 'step' : undefined}
                onClick={() => go(i)}
                disabled={
                  busy || grade.blocked || (i === 3 && live && !s.report && !s.history.length && s.env.phase !== 'ready')
                }
              >
                <Icon />
                {title}
                {i === 3 && s.report && !grade.blocked && (
                  <span className="count">{changedSinceGrade(s) ? 'Recheck' : s.report.score}</span>
                )}
              </button>
            )
          })}
        </nav>
        <div className="aside-base">
          <a className="case-switch" tabIndex={busy ? -1 : 0} href={busy ? undefined : '/iam-001'}>
            IAM-001 · Permissions <ChevronRight />
          </a>
          <button disabled={busy || grade.blocked} {...menu.dialogButton(() => menu.showDialog(guide.current))}>
            <CircleHelp />
            Practice guide
          </button>
          <button disabled={active || busy || grade.blocked} {...menu.dialogButton(() => ask('restart'))}>
            <RotateCcw />
            Restart lab
          </button>
          <div className="local">
            <Monitor />
            <div>
              <b>{live ? 'AWS console' : isDemo ? 'Offline demo' : 'Local practice'}</b>
              <small>
                Attempt {s.attempt} · {s.env.region || 'Offline'}
              </small>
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
            <button onClick={() => go(0)} disabled={busy || grade.blocked}>
              S3-003
            </button>
            <ChevronRight />
            <strong>{steps[page]}</strong>
          </div>
          <div role="status" className="saved">
            {grade.blocked ? (
              'Reload needed'
            ) : busy ? (
              'Working…'
            ) : error ? (
              'Check workspace'
            ) : live ? (
              'AWS console'
            ) : (
              <>
                <Check /> {isDemo ? 'Temporary demo' : 'Saved locally'}
              </>
            )}
          </div>
        </header>
        <main id="main" tabIndex={-1} {...stepLabel('S3-003', steps[page], page === 3 && !!s.report && !grade.blocked)}>
          {grade.notice}
          {page === 3 && !grade.blocked && <ReopenedReport scenario="s3-003" state={s} />}
          {issue}
          {s.mode === 'local' && (
            <Interrupted key={'backup-' + s.attempt} scenario="s3-003" state={s}
              reviewWork={page === 2 ? undefined : () => go(2)}
              blocked={busy || !!error || grade.blocked} viewGrade={() => go(3)} />
          )}
          <fieldset hidden={grade.blocked} className="screen" disabled={busy || (s.mode === 'local' && !!error)}>
            {current && (
              <ExportStatus key={current.name + current.requested} s={s} transfer={current} start={start} />
            )}
            {live && resuming && ['warming', 'ready'].includes(s.env.phase) && (
              <ResumeGuide
                s={s}
                act={act}
                guide={() => {
                  go(2)
                  requestAnimationFrame(() =>
                    document.querySelector('.rr-guide')?.scrollIntoView({ block: 'start' }),
                  )
                }}
                dismiss={() => resume(false)}
              />
            )}
            {active && page !== 2 && !finished && (
              <div className="rr-banner">
                {s.env.phase === 'warming' && (
                  <SetupTimer seconds={seconds} until={s.env.readyAt!} act={act} />
                )}
                <button className="link" onClick={() => go(2)}>
                  {s.env.phase === 'ready'
                    ? 'Open recovery guide'
                    : s.env.phase === 'warming'
                      ? 'Prepare console access'
                      : 'Manage bucket'}{' '}
                  <ArrowRight />
                </button>
              </div>
            )}
            {page === 0 ? (
              <Intro s={s} act={act} ask={ask} />
            ) : page === 1 ? (
              <Evidence s={s} act={act} />
            ) : page === 2 ? (
              <>
                <div className="heading">
                  <h1>Restore the register</h1>
                  <p>Recover the approved bytes as a new version. Do not remove past revisions.</p>
                </div>
                <div className="rr-summary">
                  <div>
                    <b>Incident · {s.event || 'Not selected'}</b>
                    <small>Recovery source · {s.choice || 'Not selected'}</small>
                    {!live && <small role="status" className="rr-copy-notice">{copyNotice}</small>}
                  </div>
                  <button className="link" onClick={() => go(1)}>
                    Review evidence
                  </button>
                </div>
                {live ? (
                  <ConsoleRecovery s={s} ask={ask} act={act} seconds={seconds} />
                ) : (
                  <LocalRecovery s={s} ask={ask} act={act} />
                )}
              </>
            ) : (
              <Debrief start={start} s={s} act={act} ask={ask} />
            )}
            <div className="dock">
              {page > 0 ? (
                <button className="link" onClick={() => go(page - 1)}>
                  {finished ? 'Review recovery' : 'Back'}
                </button>
              ) : (
                <small>S3 Versioning</small>
              )}
              {page === 3 && changedSinceGrade(s) ? (
                <button className="primary" onClick={() => act('grade', '', 3)}>
                  Check recovery
                </button>
              ) : finished && s.env.phase === 'ready' ? (
                <button className="primary" onClick={() => ask('end')}>
                  End lab and save report
                </button>
              ) : finished ? (
                <ReportDownload s={s} start={start} primary />
              ) : page === 2 && s.env.phase === 'warming' && seconds === 0 ? (
                <button className="primary" onClick={() => act('seed', 'confirm')}>
                  Prepare training records
                </button>
              ) : page === 2 && !['local', 'ready'].includes(s.env.phase) ? (
                s.env.phase === 'deleted' && s.report ? (
                  <button className="secondary" onClick={() => go(3)}>
                    View debrief
                  </button>
                ) : s.env.phase === 'deleted' && s.env.ended ? (
                  <ReportDownload s={s} start={start} />
                ) : (
                  <small>{s.env.phase === 'warming' ? 'Preparing S3' : 'S3 lab'}</small>
                )
              ) : (
                <button
                  className="primary"
                  onClick={() => (page === 2 ? act('grade', '', 3) : go(page === 3 ? 2 : page + 1))}
                >
                  {next}
                  <ArrowRight />
                </button>
              )}
            </div>
          </fieldset>
        </main>
      </div>
      <RecoveryGuide dialog={guide} page={page} live={live} />
      <dialog ref={dialog} aria-labelledby="rr-confirm">
        {prompts && (
          <>
            <h2 id="rr-confirm">{prompts[0]}</h2>
            <p>{prompts[1]}</p>
            {pending.action === 'restart' && s.mode === 'local' && (
              <RestartChoice incident="s3" repeat={repeat} choose={chooseRepeat} />
            )}
            {pending.action === 'end' && (
              <label className="rr-export-option">
                <input
                  type="checkbox"
                  checked={exportOnEnd}
                  onChange={(e) => setExportOnEnd(e.target.checked)}
                />
                <span>
                  Download one report after cleanup
                  <small>
                    {s.report
                      ? 'Includes the last recorded grade and cleanup details.'
                      : 'Includes cleanup details without a final grade.'}
                  </small>
                  {changedSinceGrade(s) && (
                    <small>
                      The bucket changed since grading. Cancel and check recovery to update the grade.
                    </small>
                  )}
                </span>
              </label>
            )}
            {pending.action === 'end' && exportOnEnd && (
              <label className="rr-format">
                Report format
                <select value={format} onChange={(e) => setFormat(e.target.value as Format)}>
                  <option value="json">JSON · Structured data</option>
                  <option value="html">HTML · Read and print offline</option>
                </select>
              </label>
            )}
            <div className="group">
              <button className="secondary" onClick={() => dialog.current?.close()}>
                Cancel
              </button>
              <button
                className="primary"
                onClick={() => {
                  dialog.current?.close()
                  act(pending.action, pending.value, pending.action === 'restart' ? 0 : undefined)
                }}
              >
                {prompts[2]}
              </button>
            </div>
          </>
        )}
      </dialog>
    </div>
  )
}
