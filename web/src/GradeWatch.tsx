import { useEffect, useState } from 'react'
import { gradeChannel, workspaceId } from './model'

type Snapshot = { attempt: number; revision: number; report: { score: number } | null }
type Path = 'incident' | 'recovery' | 'trail'
type Issue = 'unavailable' | 'changed' | 'workspace'

// Watch only a displayed, saved local grade. Never replace a working draft,
// replay a write, or start a new grade in response to another tab.
export function useGradeWatch(path: Path, saved?: Snapshot) {
  const [issue, setIssue] = useState<Issue>()
  const [retry, checkAgain] = useState(0)
  const attempt = saved?.attempt
  const revision = saved?.revision
  const score = saved?.report?.score
  const active = !!workspaceId && score !== undefined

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
        const response = await fetch('/api/' + path, { signal, cache: 'no-store' })
        if (!response.ok) throw new Error('Workspace unavailable')
        const data = await response.json()
        if (signal.aborted) return
        const current: Snapshot = path === 'incident' ? data.state : data
        if (response.headers.get('X-Lab-Workspace') !== workspaceId) {
          changed = true
          setIssue('workspace')
        } else if (
          current.attempt !== attempt ||
          current.revision !== revision ||
          current.report?.score !== score
        ) {
          changed = true
          setIssue('changed')
        } else {
          setIssue(undefined)
        }
      } catch {
        if (!signal.aborted) setIssue('unavailable')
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
  }, [active, attempt, revision, score, path, retry])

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
