import { useEffect, useState } from 'react'
import {
  gradeChannel, readLocalAttempt, sameJson, WorkspaceConflict, workspaceId, type GradeSnapshot, type LocalPath,
} from './model'

type Issue = 'unavailable' | 'changed' | 'workspace'

// Two restored copies can have the same counters and score but different
// submitted answers. Ignore transient fields such as the live preview time.
function sameCheck(a: GradeSnapshot, b: GradeSnapshot) {
  return a.attempt === b.attempt && a.revision === b.revision && a.seed === b.seed && a.batch === b.batch &&
    sameJson(a.draft, b.draft) && sameJson(a.replay, b.replay) && sameJson(a.report, b.report)
}

// Watch only a displayed, saved local grade. Never replace a working draft,
// replay a write, or start a new grade in response to another tab.
export function useGradeWatch(path: LocalPath, saved?: GradeSnapshot) {
  const [issue, setIssue] = useState<Issue>()
  const [retry, checkAgain] = useState(0)
  const active = !!workspaceId && !!saved?.report

  useEffect(() => {
    setIssue(undefined)
    if (!active) return
    const channel = gradeChannel()
    let controller: AbortController | undefined
    let changed = false
    async function refresh() {
      if (changed) return
      controller?.abort()
      controller = new AbortController()
      const { signal } = controller
      try {
        const current = await readLocalAttempt(path, signal)
        if (signal.aborted) return
        if (!saved || !sameCheck(current, saved)) {
          changed = true
          setIssue('changed')
        } else {
          setIssue(undefined)
        }
      } catch (error) {
        if (signal.aborted) return
        changed = error instanceof WorkspaceConflict
        setIssue(changed ? 'workspace' : 'unavailable')
      }
    }
    const notified = (event: MessageEvent) => {
      if (event.data === path) void refresh()
    }
    const restored = (event: PageTransitionEvent) => {
      if (event.persisted) void refresh()
    }
    const visible = () => {
      if (!document.hidden) void refresh()
    }
    channel?.addEventListener('message', notified)
    window.addEventListener('pageshow', restored)
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', visible)
    void refresh()
    return () => {
      controller?.abort()
      channel?.removeEventListener('message', notified)
      window.removeEventListener('pageshow', restored)
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [active, saved, path, retry])

  if (!active || !issue) return { blocked: false, notice: null }
  const notice = issue === 'unavailable' ? (
    <div role="alert" className="notice">
      Showing the last snapshot. Could not check the saved attempt.
      <button className="secondary" onClick={() => checkAgain((n) => n + 1)}>
        Retry connection
      </button>
    </div>
  ) : (
    <div className="card pad grade-changed" role="alert">
      <h1>{issue === 'workspace' ? 'Different workspace' : 'This grade is out of date'}</h1>
      <p>
        {issue === 'workspace'
          ? 'This address now serves another workspace. Reopen the original workspace to resume your attempt.'
          : 'The saved attempt changed. Reload the latest work before reviewing or exporting a grade.'}
      </p>
      <button className="primary" onClick={() => location.reload()}>
        {issue === 'workspace' ? 'Open current workspace' : 'Reload saved attempt'}
      </button>
    </div>
  )
  return { blocked: issue !== 'unavailable', notice }
}
