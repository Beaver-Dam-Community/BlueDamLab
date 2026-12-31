import { useEffect, useRef, useState } from 'react'
import { downloadJson } from './downloadJson'
import { grantDraft } from './kmsModel'
import { request, readLocalAttempt, sameJson, WorkspaceConflict, workspaceId, type LocalPath } from './model'
import { DraftChanges, type AnswerLabels } from './DraftChanges'
import { isDemo, scopedKey, visitStorage } from './visitStorage'

type Scenario = 'iam-001' | 'trail-001' | 's3-003' | 'kms-001'
type Version = { attempt: number; revision: number; seed?: number }
type Task = { action: 'save'; draft: object } | { action: 'grade'; draft?: object } |
  { action: 'copy' | 'cite' | 'choose'; value: string; copyNumber?: number }
type Backup = Version & Task & { time: number }

const prefix = (scenario: Scenario, attempt: number, workspace = workspaceId) =>
  scopedKey(['pending', workspace, scenario, attempt, ''].join('/'))

// One writer per document. A queued save may finish after a newer edit.
// Only the latest acknowledgement may remove that writer's backup.
let pending: { key: string; task: Backup } | undefined
export function checkpoint(scenario: Scenario, { attempt, revision, seed }: Version, task: Task) {
  if (!workspaceId) return
  const key = pending?.key ?? prefix(scenario, attempt) + crypto.randomUUID()
  const shift = scenario === 'kms-001' ? { seed } : {}
  pending = { key, task: { ...task, ...shift, attempt, revision, time: Date.now() } }
  persist(pending)
  return pending
}

function persist(entry: NonNullable<typeof pending>) {
  try {
    visitStorage().setItem(entry.key, JSON.stringify(entry.task))
  } catch {
    // A blocked or full browser store must never stop the SQLite write.
    forget(entry.key)
  }
}

function forget(key: string) {
  try {
    visitStorage().removeItem(key)
  } catch {
    // The next visit still checks the server revision before offering a retry.
  }
}

export function confirmed(entry: typeof pending, saved: Version) {
  if (!pending || !entry) return
  if (entry === pending) {
    forget(entry.key)
    pending = undefined
  } else if (pending.key === entry.key) {
    pending.task.revision = saved.revision
    persist(pending)
  }
}

const choices = {
  retry: 'Connected. Your saved version is unchanged. Retry to save the answers in this tab.',
  changed: 'The saved work changed. Download your draft before reloading. This tab cannot overwrite the newer work.',
  saved: 'The saved answers already match this tab. You can reopen them without submitting again.',
}

function backedUp() {
  try {
    return !!pending && visitStorage().getItem(pending.key) === JSON.stringify(pending.task)
  } catch {
    return false
  }
}

// On first load there is no in-memory draft to protect.
export function WorkspaceUnavailable() {
  return (
    <main className="workspace-unavailable">
      <h1>Workspace unavailable</h1>
      <p role="alert">
        Check that the local server is running and reload. If the problem continues,{' '}
        {isDemo ? 'keep this demo running' : 'keep the original workspace'} and check the other incidents.
      </p>
      <div className="group">
        <button className="secondary" onClick={() => location.reload()}>Reload</button>
        <a tabIndex={0} href="/">All incidents</a>
      </div>
    </main>
  )
}

// Check the original workspace before leaving a tab that may be the only
// remaining copy of a draft. This GET never repeats the failed action.
export function ReloadWorkspace({ path, beforeReload, className = 'link' }: {
  path: LocalPath
  beforeReload?: () => void
  className?: string
}) {
  const [checking, wait] = useState(false)
  const [message, explain] = useState('')
  const [choice, offer] = useState<keyof typeof choices>()
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])

  async function reload(action: 'review' | 'retry' | 'leave' | 'open') {
    if (active.current) return
    if (workspaceId) {
      const controller = new AbortController()
      active.current = controller
      wait(true)
      explain('')
      const timer = window.setTimeout(() => controller.abort(), 5000)
      try {
        const current = await readLocalAttempt(path, controller.signal)
        if (controller.signal.aborted) return
        const entry = pending
        if (action !== 'leave' && entry?.task.action === 'save' &&
            (current.attempt !== entry.task.attempt || !backedUp())) {
          const { attempt, revision, draft } = entry.task
          const sameShift = current.attempt === attempt && (path !== 'kms' || entry.task.seed === current.seed)
          const unchanged = sameShift && current.revision === revision
          const saved = sameShift && sameJson(current.draft, draft)
          if (saved && action === 'open') {
            confirmed(entry, current)
          } else if (!saved && unchanged && action === 'retry') {
            const next = await request<Version>(path === 'incident' ? 'save' : path,
              { attempt, revision, action: 'save', draft }, controller.signal)
            confirmed(entry, next)
          } else {
            offer(saved ? 'saved' : unchanged ? 'retry' : 'changed')
            return
          }
        }
      } catch (e) {
        offer(undefined)
        explain(e instanceof WorkspaceConflict && action === 'retry'
          ? 'The saved attempt changed. Download your draft and check the connection again.'
          : e instanceof WorkspaceConflict
          ? isDemo
            ? 'This is a different demo. Save any unsent answers before opening a new demo.'
            : 'Different workspace. Restart the original workspace at this address, then try Reload again.'
          : 'Still disconnected. This tab is still open. Check the local server and try Reload again.')
        return
      } finally {
        window.clearTimeout(timer)
        active.current = null
        wait(false)
      }
    }
    beforeReload?.()
    location.reload()
  }
  return (
    <>
      {choice ? (
        <div className="resume-choice">
          <p>{choices[choice]}</p>
          <div className="group">
            {choice === 'retry' && (
              <button className="secondary" disabled={checking} onClick={() => reload('retry')}>
                Retry saving draft
              </button>
            )}
            <button className="link" disabled={checking} onClick={() => reload(choice === 'saved' ? 'open' : 'leave')}>
              {choice === 'saved' ? 'Open saved answers' : 'Reload without saving'}
            </button>
          </div>
        </div>
      ) : (
        <button className={className} disabled={checking} onClick={() => reload('review')}>
          {checking ? 'Checking connection…' : 'Reload'}
        </button>
      )}
      {message && <small>{message}</small>}
    </>
  )
}

export function writeError(error: unknown) {
  if (!(error instanceof TypeError)) return error instanceof Error ? error.message : 'Could not save your work.'
  if (backedUp()) {
    if (isDemo) return 'Connection interrupted. Keep this demo running and reload this tab to review the backup. Stopping the demo discards progress.'
    return 'Connection interrupted. A browser backup is available. Reload here when connected. If the server stopped, reopen the same workspace and add --port ' +
      (location.port || '80') + ' to the launch command. Use this browser profile.'
  }
  if (pending?.task.action === 'save')
    return 'The last save could not be confirmed. No browser backup. Keep this tab open or download a copy.'
  return 'Connection interrupted. Check the server. Save a copy of any unsent answers before reloading.'
}

export function hasBackup(scenario: Scenario, attempt: number, workspace: string) {
  // A dashboard refresh may point at another workspace on the same port.
  // Inspect only the scope returned alongside these attempts, without deleting anything.
  return backups(scenario, attempt, workspace, false).length > 0
}

function backups(scenario: Scenario, attempt: number, workspace = workspaceId, prune = true) {
  if (!workspace) return []
  const found: NonNullable<typeof pending>[] = []
  try {
    const storage = visitStorage()
    const start = prefix(scenario, attempt, workspace)
    for (const key of Object.keys(storage).filter(k => k.startsWith(start))) {
      // A rerender during this document's active write is not a recovery.
      if (key === pending?.key) continue
      try {
        const task = JSON.parse(storage.getItem(key) || 'null')
        if (task?.attempt !== attempt || !Number.isSafeInteger(task.revision) || task.revision < 0 ||
            !Number.isSafeInteger(task.time) || Date.now() - task.time > 7 * 86400000) {
          if (prune) forget(key)
          continue
        }
        if (task.action === 'grade' || (scenario === 's3-003'
          ? ['copy', 'cite', 'choose'].includes(task.action) && typeof task.value === 'string'
          : task.action === 'save' && task.draft && typeof task.draft === 'object')) {
          found.push({ key, task })
        }
      } catch {
        if (prune) forget(key)
      }
    }
  } catch {
    // Server state remains authoritative without browser storage.
  }
  return found.sort((a, b) => b.task.time - a.task.time)
}

type Props = AnswerLabels & {
  scenario: Scenario
  state: Version & {
    draft?: object
    report: unknown
    needsReview?: boolean
    replay?: { copies: number[]; event: string; choice: string }
    observation?: { timeline: { id: string; matches: string | null }[] }
  }
  blocked: boolean
  viewGrade: () => void
  reviewWork?: () => void
}

export function Interrupted({ scenario, state, blocked, viewGrade, reviewWork, file, causes, grants }: Props) {
  const [entries, setEntries] = useState(() => backups(scenario, state.attempt))
  const [error, fail] = useState('')
  const [busy, lock] = useState(false)
  const [deferred, defer] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const later = useRef<HTMLButtonElement>(null)
  const reopen = useRef<HTMLButtonElement>(null)
  const entry = entries[0]
  useEffect(() => {
    if (!entry) return
    if (deferred) reopen.current?.focus()
    else {
      dialog.current?.showModal()
      later.current?.focus()
    }
  }, [entry, deferred])
  if (!entry) return state.needsReview ? (
    <div role="alert" className="notice pending-review">
      <span>The saved grade could not be reproduced. Review your saved work and check again for a current score.</span>
      {reviewWork && (
        <button className="secondary" disabled={blocked} onClick={reviewWork}>
          {scenario === 'iam-001' ? 'Review saved policy' : scenario === 's3-003'
            ? 'Review saved register' : scenario === 'kms-001' ? 'Review saved grants' : 'Review saved selector'}
        </button>
      )}
    </div>
  ) : null
  const { task, key } = entry
  const sameShift = scenario !== 'kms-001' || task.seed === undefined || state.seed === task.seed
  const same = state.revision === task.revision && sameShift
  // Another tab can create exactly the expected number of copies. Compare
  // the simulated bytes via the inventory rather than attributing the save.
  const timeline = state.observation?.timeline
  const found = task.action === 'copy' && task.copyNumber !== undefined &&
    state.revision === task.revision + 1 && state.replay?.copies.length === task.copyNumber
    ? timeline?.find(row => row.id === 'local-copy-' + task.copyNumber)
    : undefined
  const source = task.action === 'copy' ? timeline?.find(row => row.id === task.value) : undefined
  const different = found?.matches && source?.matches && found.matches !== source.matches
  const selected = (task.action === 'cite' && state.replay?.event === task.value) ||
    (task.action === 'choose' && state.replay?.choice === task.value)
  // IAM, KMS and TRAIL include answers in a grade request. A different writer can
  // win the same revision, even with the same total score. S3 grades server state.
  const draft = 'draft' in task && task.draft && typeof task.draft === 'object' ? task.draft : undefined
  const unsaved = draft && (!sameShift || !sameJson(state.draft, draft))
  const differentGrade = task.action === 'grade' && unsaved && state.report != null && !same
  const graded = task.action === 'grade' && !unsaved && state.report != null && state.revision === task.revision + 1
  const saved = task.action === 'save' && !unsaved
  const retry = !blocked && same && !saved && !selected && task.action !== 'grade'
  if (deferred) return (
    <div className="notice pending-review">
      <span>{entries.length === 1 ? 'One backup is waiting for review.' : entries.length + ' backups are waiting for review.'}</span>
      <button ref={reopen} className="secondary" disabled={blocked} onClick={() => defer(false)}>
        Review interrupted work
      </button>
    </div>
  )
  function postpone() {
    if (busy) return
    dialog.current?.close()
    defer(true)
  }
  function dismiss() {
    forget(key)
    fail('')
    setEntries(entries.slice(1))
    if (graded) viewGrade()
  }
  async function restore() {
    if (busy || !retry) return
    lock(true)
    const { attempt, revision } = task
    try {
      if (task.action === 'save') {
        const path = scenario === 'iam-001' ? 'save' : scenario === 'kms-001' ? 'kms' : 'trail'
        await request(path, { attempt, revision, action: 'save', draft: task.draft })
      } else {
        await request('recovery', { attempt, revision, action: task.action, value: task.value })
      }
      forget(key)
      location.reload()
    } catch (e) {
      fail(e instanceof Error ? e.message : 'Check the local server and reload.')
      lock(false)
    }
  }
  function download() {
    const file = scenario === 'kms-001' && draft && typeof task.seed === 'number'
      ? grantDraft(task.seed, draft) : { scenario, ...task }
    downloadJson(file, scenario + '-interrupted-a' + task.attempt + '.json')
  }
  return (
    <dialog key={key} ref={dialog} aria-labelledby="resume-title" onCancel={e => {
      e.preventDefault()
      postpone()
    }}>
      <h2 id="resume-title">
        {differentGrade ? 'Different answers graded' : graded ? 'Grade saved' : saved ? 'Draft saved' : selected ? 'Selection saved'
          : different ? 'Different version found' : found ? 'New version found' : 'Interrupted work'}
      </h2>
      <small>{scenario.toUpperCase()} · Attempt {task.attempt} · {new Date(task.time).toLocaleString()}</small>
      <p>
        {differentGrade ? 'The saved grade belongs to different answers. Compare them with this browser backup before continuing.'
          : graded ? 'The server recorded a grade. Review it without grading twice.'
          : selected ? 'The saved selection already matches your request. No retry is needed.'
          : different ? <>The new version <code>{found.id}</code> matches <code>local-{found.matches}</code>.
            Its contents differ from your requested source. Review the current register before copying again.</>
          : found ? <>A new version <code>{found.id}</code> is already present. {source?.matches && found.matches === source.matches &&
            'Its contents match the requested source. '}Check the current register before making another copy.</>
          : saved ? 'Your saved answers already match the browser backup.'
          : !same ? 'The saved version changed. Check the current state before repeating any action. This backup cannot overwrite it.'
          : task.action === 'grade' ? 'No new grade was recorded. Review your answers and run the check again.'
          : task.action === 'save' ? 'The browser kept an unsaved draft. Restoring it replaces the saved answers and requires a new check.'
          : 'The server did not record this action. Retry it once or keep the saved version.'}
      </p>
      {unsaved && (
        <DraftChanges saved={state.draft} backup={draft} file={file} causes={causes} grants={grants} />
      )}
      {'value' in task && <p>Requested action · {task.action} <code>{task.value}</code></p>}
      {unsaved && <small>Keep saved version discards this browser backup.</small>}
      {unsaved && scenario === 'kms-001' && typeof task.seed === 'number' &&
        <small>Use Download backup to keep this plan for a separate demo with <code>demo --from-draft</code>.</small>}
      {error && <p role="alert">{error}</p>}
      <div className="group">
        <button ref={later} className="secondary" disabled={busy} onClick={postpone}>Review later</button>
        <button className={graded ? 'primary' : 'secondary'} disabled={busy} onClick={dismiss}>
          {graded ? 'View saved grade' : 'Keep saved version'}
        </button>
        {unsaved && <button className="secondary" onClick={download}>Download backup</button>}
        {retry && <button className="primary" disabled={busy} onClick={restore}>
          {task.action === 'save' ? 'Restore draft' : task.action === 'copy' ? 'Retry copy' : 'Retry selection'}
        </button>}
      </div>
    </dialog>
  )
}
