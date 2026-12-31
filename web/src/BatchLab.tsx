import { useEffect, useRef, useState, type ComponentType, type ReactNode, type RefObject } from 'react'
import {
  ArrowLeft, ArrowRight, BookOpen, Check, CircleHelp, ClipboardCheck, FileText,
  Monitor, RotateCcw, ScanSearch, X, type LucideIcon,
} from 'lucide-react'
import { IncidentMenu, useIncidentMenu } from './IncidentMenu'
import { ReopenedReport } from './ReopenedReport'
import { RestartChoice, restartNotice } from './RestartChoice'
import { stepLabel } from './GradeReview'
import { useGradeWatch } from './GradeWatch'
import { request, type GradeSnapshot } from './model'
import { checkpoint, confirmed, ReloadWorkspace, Interrupted, WorkspaceUnavailable, writeError } from './Interrupted'
import { initialStep, isDemo, workspaceKey, visitStorage } from './visitStorage'

type LabPath = 'trail' | 'kms'
export type SaveStatus = 'saving' | 'saved' | 'unsaved'
type Shift = Omit<GradeSnapshot, 'replay'> & {
  seed: number
  draft: object
  needsReview?: boolean
  causes?: Record<string, string>
  grants?: Record<string, string>
}

const scenarios = { trail: 'trail-001', kms: 'kms-001' } as const

export function batchKey(path: LabPath, s: Pick<Shift, 'attempt' | 'seed'>, workspace?: string) {
  return workspaceKey(scenarios[path] + '/' + s.seed + '/' + s.attempt, workspace)
}

type Props<S extends Shift> = {
  path: LabPath
  title: string
  workflow: string
  editor: string
  editorIcon: LucideIcon
  gradeAction: string
  Guide: ComponentType<{ dialog: RefObject<HTMLDialogElement | null>; page: number }>
  downloadDraft: (s: S) => void
  children: (s: S, page: number, edit: (patch: Partial<S['draft']>) => void, status: SaveStatus,
    go: (step: number) => void, restart: ReactNode) => ReactNode
}

// Each edit is backed up immediately. Serialize writes against the last
// committed revision so that a queued grade can never overtake a save.
export function BatchLab<S extends Shift>({
  path, title, workflow, editor, editorIcon, gradeAction, Guide, downloadDraft, children,
}: Props<S>) {
  const scenario = scenarios[path]
  const steps = ['Briefing', 'Evidence', editor, 'Debrief']
  const icons = [FileText, ScanSearch, editorIcon, ClipboardCheck]
  const [s, set] = useState<S>()
  const [page, change] = useState(0)
  const [pending, wait] = useState(false)
  const [busy, lock] = useState(false)
  const [error, fail] = useState('')
  const menu = useIncidentMenu()
  const guide = useRef<HTMLDialogElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const [repeat, chooseRepeat] = useState(false)
  const saved = useRef<S | null>(null)
  const queue = useRef(Promise.resolve())
  const version = useRef(0)
  const failed = useRef(false)
  const reloading = useRef(false)
  const problem = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (error) problem.current?.focus()
  }, [error])
  useEffect(() => {
    request<S>(path)
      .then((data) => {
        saved.current = data
        set(data)
        change(initialStep(batchKey(path, data), scenario, data))
      })
      .catch(() => fail('Could not open the local workspace. Check the local server and reload.'))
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
      if (next) visitStorage().setItem(batchKey(path, next), String(step))
    } catch {
      /* Optional visit state */
    }
    menu.goToStep()
  }
  function submit(action: 'save' | 'grade' | 'restart', draft: S['draft'] | null) {
    if (!s || busy || failed.current) return
    const ticket = ++version.current
    const backup = action === 'save' && draft
      ? checkpoint(scenario, saved.current || s, { action, draft }) : undefined
    wait(true)
    if (action !== 'save') lock(true)
    else if (draft) set({ ...s, draft, report: null })
    queue.current = queue.current
      .then(async () => {
        if (!saved.current || failed.current) return
        const { attempt, revision } = saved.current
        const writing = action === 'grade' ? checkpoint(scenario, saved.current, { action, draft: draft ?? undefined }) : backup
        const next = await request<S>(path, {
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
  const grade = useGradeWatch(path, page === 3 && !pending && !error ? s : undefined)
  if (!s) return error ? <WorkspaceUnavailable /> : <main role="status">Opening the local workspace…</main>
  const edit = (patch: Partial<S['draft']>) => submit('save', { ...s.draft, ...patch })
  const next = ['Review evidence', 'Edit ' + editor.toLowerCase(), gradeAction, 'Review ' + editor.toLowerCase()][page]
  return (
    <div className={path === 'trail' ? 'shell ta' : 'shell km'}>
      <IncidentMenu menu={menu} busy={pending}>
        <div className="aside-case">
          <span>Step {page + 1} of 4 · Easy</span>
          <b>{scenario.toUpperCase()}</b>
          <div>{title}</div>
        </div>
        <nav aria-label={workflow}>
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
                {index === 3 && s.report && !error && !grade.blocked && <span className="count">{s.report.score}</span>}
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
              {scenario.toUpperCase()}
            </button>{' '}
            / <strong>{steps[page]}</strong>
          </div>
          <div className="saved" role="status">
            {error || grade.blocked ? <X /> : <Check />}
            {grade.blocked ? 'Reload needed' : error ? 'Unsaved' : pending ? 'Saving…' : isDemo ? 'Temporary demo' : 'Saved locally'}
          </div>
        </header>
        <main id="main" tabIndex={-1} {...stepLabel(scenario.toUpperCase(), steps[page], page === 3 && !!s.report && !grade.blocked)}>
          {grade.notice}
          {page === 3 && !grade.blocked && !error && <ReopenedReport scenario={scenario} state={s} />}
          <Interrupted key={'backup-' + s.attempt} scenario={scenario} state={s} causes={s.causes} grants={s.grants}
            reviewWork={page === 2 ? undefined : () => go(2)}
            blocked={pending || busy || !!error || grade.blocked} viewGrade={() => go(3)} />
          {error && (
            <div role="alert" className="notice" ref={problem} tabIndex={-1}>
              {error}
              <button className="secondary" onClick={() => downloadDraft(s)}>
                Download draft
              </button>
              <ReloadWorkspace path={path} className="secondary" beforeReload={() => { reloading.current = true }} />
            </div>
          )}
          <fieldset hidden={grade.blocked || (!!error && page === 3)} key={page} className="screen" disabled={busy || !!error}>
            {children(s, page, edit, error ? 'unsaved' : pending ? 'saving' : 'saved', go,
              <button className="secondary" disabled={pending || !!error || grade.blocked} {...menu.dialogButton(confirmRestart)}>
                <RotateCcw /> Choose next shift
              </button>
            )}
            <div className={page === 0 || (path === 'kms' && page === 2) ? 'row ta-actions dock' : 'row ta-actions'}>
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
      <Guide dialog={guide} page={page} />
      <dialog ref={dialog} aria-labelledby="ta-dialog">
        <div className="row">
          <h2 id="ta-dialog">Restart this lab?</h2>
          <button aria-label="Close dialog" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </div>
        <p>{restartNotice()}</p>
        <RestartChoice incident={path} repeat={repeat} choose={chooseRepeat} />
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
