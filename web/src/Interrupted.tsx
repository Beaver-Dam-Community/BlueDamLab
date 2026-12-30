import { useEffect, useRef, useState } from 'react'
import { request, workspaceId } from './model'
import { scopedKey, visitStorage } from './visitStorage'

type Scenario = 'iam-001' | 'trail-001' | 's3-003'
type Version = { attempt: number; revision: number }
type Task = { action: 'save'; draft: object } | { action: 'grade' } |
  { action: 'copy' | 'cite' | 'choose'; value: string; copyNumber?: number }
type Backup = Version & Task & { time: number }

const prefix = (scenario: Scenario, attempt: number) =>
  scopedKey(['pending', workspaceId, scenario, attempt, ''].join('/'))

// One writer per document. A queued save may finish after a newer edit.
// Only the latest acknowledgement may remove that writer's backup.
let pending: { key: string; task: Backup } | undefined
export function checkpoint(scenario: Scenario, { attempt, revision }: Version, task: Task) {
  if (!workspaceId) return
  const key = pending?.key ?? prefix(scenario, attempt) + crypto.randomUUID()
  pending = { key, task: { ...task, attempt, revision, time: Date.now() } }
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

export function discardPending() {
  if (pending) forget(pending.key)
  pending = undefined
}

export function writeError(error: unknown) {
  if (!(error instanceof TypeError)) return error instanceof Error ? error.message : 'Could not save your work.'
  try {
    if (pending && visitStorage().getItem(pending.key)) {
      return 'Connection interrupted. A browser backup is available. Reconnect to the same local server and reload to check what was saved.'
    }
  } catch {
    // No backup can be confirmed.
  }
  return 'Connection interrupted. Check the server. Save a copy of any unsent answers before reloading.'
}

function backups(scenario: Scenario, attempt: number) {
  if (!workspaceId) return []
  const found: NonNullable<typeof pending>[] = []
  try {
    const storage = visitStorage()
    const start = prefix(scenario, attempt)
    for (const key of Object.keys(storage).filter(k => k.startsWith(start))) {
      // A rerender during this document's active write is not a recovery.
      if (key === pending?.key) continue
      try {
        const task = JSON.parse(storage.getItem(key) || 'null')
        if (task?.attempt !== attempt || !Number.isSafeInteger(task.revision) || task.revision < 0 ||
            !Number.isSafeInteger(task.time) || Date.now() - task.time > 7 * 86400000) {
          forget(key)
          continue
        }
        if (task.action === 'grade' || (scenario === 's3-003'
          ? ['copy', 'cite', 'choose'].includes(task.action) && typeof task.value === 'string'
          : task.action === 'save' && task.draft && typeof task.draft === 'object')) {
          found.push({ key, task })
        }
      } catch {
        forget(key)
      }
    }
  } catch {
    // Server state remains authoritative without browser storage.
  }
  return found.sort((a, b) => b.task.time - a.task.time)
}

type Props = {
  scenario: Scenario
  state: Version & { draft?: object; report: unknown; needsReview?: boolean; replay?: { copies: number[] } }
  viewGrade: () => void
}

export function Interrupted({ scenario, state, viewGrade }: Props) {
  const [entries, setEntries] = useState(() => backups(scenario, state.attempt))
  const [error, fail] = useState('')
  const [busy, lock] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const entry = entries[0]
  useEffect(() => {
    if (entry) dialog.current?.showModal()
  }, [entry])
  if (!entry) return state.needsReview ? (
    <div role="alert" className="notice">
      The saved grade could not be reproduced. Your work is still available. Run the check again for a current score.
    </div>
  ) : null
  const { task, key } = entry
  const same = state.revision === task.revision
  const copied = task.action === 'copy' && task.copyNumber !== undefined &&
    state.revision === task.revision + 1 && state.replay?.copies.length === task.copyNumber
  const graded = task.action === 'grade' && state.report != null && state.revision === task.revision + 1
  const saved = task.action === 'save' && JSON.stringify(state.draft) === JSON.stringify(task.draft)
  const retry = same && !saved && task.action !== 'grade'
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
        const path = scenario === 'iam-001' ? 'save' : 'trail'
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
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([JSON.stringify({ scenario, ...task }, null, 2)], { type: 'application/json' }))
    link.download = scenario + '-interrupted-a' + task.attempt + '.json'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 10000)
  }
  return (
    <dialog ref={dialog} aria-labelledby="resume-title" onCancel={e => {
      e.preventDefault()
      if (!busy) dialog.current?.close()
    }}>
      <h2 id="resume-title">{graded ? 'Grade saved' : saved ? 'Draft saved' : copied ? 'New version found' : 'Interrupted work'}</h2>
      <small>{scenario.toUpperCase()} · Attempt {task.attempt} · {new Date(task.time).toLocaleString()}</small>
      <p>
        {graded ? 'The server recorded a grade. Review it without grading twice.'
          : copied ? 'A new version is already present. Check the current register before making another copy.'
          : saved ? 'Your saved answers already match the browser backup.'
          : !same ? 'The saved version changed. Check the current state before repeating any action. This backup cannot overwrite it.'
          : task.action === 'grade' ? 'No new grade was recorded. Review your answers and run the check again.'
          : task.action === 'save' ? 'The browser kept an unsaved draft. Restoring it replaces the saved answers and requires a new check.'
          : 'The server did not record this action. Retry it once or keep the saved version.'}
      </p>
      {task.action === 'save' && !saved && (
        <details>
          <summary>Preview unsaved answers</summary>
          <pre>{JSON.stringify(task.draft, null, 2)}</pre>
        </details>
      )}
      {'value' in task && <p>Requested action · {task.action} <code>{task.value}</code></p>}
      {task.action === 'save' && !saved && <small>Keep saved version discards this browser backup.</small>}
      {error && <p role="alert">{error}</p>}
      <div className="group">
        <button className={graded ? 'primary' : 'secondary'} disabled={busy} onClick={dismiss}>
          {graded ? 'View saved grade' : 'Keep saved version'}
        </button>
        {task.action === 'save' && !saved && <button className="secondary" onClick={download}>Download backup</button>}
        {retry && <button className="primary" disabled={busy} onClick={restore}>
          {task.action === 'save' ? 'Restore draft' : task.action === 'copy' ? 'Retry copy' : 'Retry selection'}
        </button>}
      </div>
    </dialog>
  )
}
