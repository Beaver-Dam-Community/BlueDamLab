import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  BookOpen,
  Check,
  ChevronRight,
  CircleHelp,
  ClipboardCheck,
  FileText,
  ListFilter,
  Monitor,
  RotateCcw,
  Save,
  ScanSearch,
  SlidersHorizontal,
  X,
} from 'lucide-react'
import { Brief } from './Brief'
import { Evidence, Findings } from './Evidence'
import { Debrief, Remedy, download } from './Remedy'
import { IncidentMenu, useIncidentMenu } from './IncidentMenu'
import { stepLabel } from './GradeReview'
import { useGradeWatch } from './GradeWatch'
import { request, running } from './model'
import { checkpoint, confirmed, ReloadWorkspace, Interrupted, WorkspaceUnavailable, writeError } from './Interrupted'
import type { Data, Attempt, Draft, ConsoleAction } from './model'
import './style.css'
import './investigation.css'
import './desk.css'
import './workflow.css'
import { Recovery } from './Recovery'
import { DeskContext, useVisit, SideDesk, CaseTools, BriefStatus } from './Workbench'
import { IamGuide } from './IamGuide'
import { Hints } from './Investigation'
import { isDemo } from './visitStorage'
import { ReopenedReport } from './ReopenedReport'
import { RestartChoice, restartNotice } from './RestartChoice'
import { Trail } from './Trail'
import { Kms } from './Kms'
import { Dashboard } from './Dashboard'
import { Handout, type Examples } from './Handout'

const screens = [
  { title: 'Briefing', icon: FileText, component: Brief },
  { title: 'Evidence', icon: ScanSearch, component: Evidence },
  { title: 'Findings', icon: ListFilter, component: Findings },
  { title: 'Remediation', icon: SlidersHorizontal, component: Remedy },
  { title: 'Debrief', icon: ClipboardCheck, component: Debrief },
]

function App({ data }: { data: Data }) {
  const [file, setFile] = useState(data.case)
  const [state, setState] = useState(data.state)
  const desk = useVisit(data, file, state)
  const page = desk.visit.page
  const menu = useIncidentMenu()
  const [pending, setPending] = useState(0)
  const [locked, lock] = useState(false)
  const [error, setError] = useState('')
  const guide = useRef<HTMLDialogElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const [repeat, chooseRepeat] = useState(false)
  const current = useRef(data.state)
  const queue = useRef(Promise.resolve())
  const failed = useRef(false)
  const reloading = useRef(false)
  const { draft } = state
  const [awsError, setAwsError] = useState('')
  const env = state.console
  const activeConsole = !!env && !['idle', 'deleted'].includes(env.phase)
  const liveBusy = running(state.live) || (!!env && ['creating', 'grading', 'deleting'].includes(env.phase))
  const frozen = liveBusy || state.live?.phase === 'attention'
  const acceptLive = (next: Attempt) => {
    if (next.attempt !== state.attempt || next.revision !== state.revision) {
      setError('This revision changed in another tab. Reload to continue.')
      failed.current = true
      return
    }
    if (env?.phase === 'grading' && next.report) go(4)
    current.current = next
    setState(next)
    setAwsError('')
  }
  useEffect(() => {
    if (!liveBusy && !(env?.phase === 'ready' && env.expires)) return
    let stopped = false
    let timer: number
    const poll = async () => {
      try {
        const { state: next } = await request<Data>('incident')
        if (!stopped && liveBusy) acceptLive(next)
        else if (
          !stopped &&
          next.attempt === state.attempt &&
          next.console?.phase !== env?.phase &&
          !failed.current
        ) {
          current.current = next
          setState(next)
        }
      } catch {
        if (!stopped) setAwsError('Connection lost. Retrying status checks. Keep the server running.')
      }
      if (!stopped) timer = window.setTimeout(poll, env?.phase === 'grading' ? 900 : 3000)
    }
    timer = window.setTimeout(poll, 1500)
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [liveBusy, state.attempt, state.revision, env?.expires, env?.phase])
  async function runConsole(action: ConsoleAction, minutes?: number) {
    if (!env || locked || frozen) return
    lock(true)
    setAwsError('')
    try {
      await queue.current
      if (failed.current) return
      const { attempt, revision } = current.current
      const next = await request<Attempt>('console', { action, minutes, attempt, revision, confirm: true })
      current.current = next
      setState(next)
      go(3)
    } catch (e) {
      setAwsError(e instanceof Error ? e.message : 'Reload to check the lab.')
    } finally {
      lock(false)
    }
  }
  async function deploy() {
    if (locked || frozen || pending || !data.awsRegion || !state.report) return
    lock(true)
    setAwsError('')
    try {
      const next = await request<Attempt>('live', {
        attempt: state.attempt,
        revision: state.revision,
        confirm: true,
      })
      acceptLive(next)
    } catch (e) {
      setAwsError(e instanceof Error ? e.message : 'Check the debrief before retrying.')
    } finally {
      lock(false)
    }
  }
  function go(index: number) {
    desk.patch({ page: index, view: 'Overview', ...(index > 0 ? { opened: true } : {}) })
    menu.goToStep()
  }
  useEffect(() => {
    if (!pending && !error) return
    const warn = (ev: BeforeUnloadEvent) => {
      if (!reloading.current) {
        ev.preventDefault()
        ev.returnValue = true
      }
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [pending, error])
  function update(action: 'save' | 'validate' | 'restart', next: Draft) {
    if (failed.current || locked || frozen) return
    setAwsError('')
    setPending((n) => n + 1)
    const backup = action === 'save' ? checkpoint('iam-001', current.current, { action, draft: next }) : undefined
    if (action === 'save') setState((prev) => ({ ...prev, draft: next, report: null, live: null }))
    else lock(true)
    queue.current = queue.current
      .then(async () => {
        if (failed.current) return
        const { attempt, revision } = current.current
        const writing = action === 'validate' ? checkpoint('iam-001', current.current, { action: 'grade', draft: next }) : backup
        const response = await request<Attempt>(action, {
          attempt, revision, draft: next, sameShift: action === 'restart' && repeat || undefined,
        })
        confirmed(writing, response)
        current.current = response
        if (action === 'save') setState(prev => ({ ...prev, revision: response.revision, previous: response.previous }))
        if (action !== 'save') {
          if (action === 'restart') {
            const fresh = await request<Data>('incident')
            if (fresh.state.attempt !== response.attempt || fresh.state.revision !== response.revision)
              throw new Error('Another tab changed the case. Reload to continue.')
            setFile(fresh.case)
          }
          setState(response)
          if (action === 'restart') desk.reset()
          go(action === 'restart' ? 0 : 4)
        }
      })
      .catch((e) => {
        failed.current = true
        setError(writeError(e))
      })
      .finally(() => {
        setPending((n) => n - 1)
        if (action !== 'save') lock(false)
      })
  }
  function openRestart() {
    chooseRepeat(false)
    menu.showDialog(dialog.current)
  }
  const Screen = screens[page].component
  const grade = useGradeWatch(
    'incident',
    page === 4 && !data.awsRegion && !env && !pending && !error ? state : undefined,
  )
  return (
    <DeskContext.Provider value={desk}>
      <div className="shell">
        <IncidentMenu menu={menu} busy={!!pending || locked}>
          <div className="aside-case">
            <span>
              Step {page + 1} of {screens.length} · {desk.visit.support}
            </span>
            <b>{file.id}</b>
            <div>{file.title}</div>
          </div>
          <nav aria-label="Incident workflow">
            {screens.map(({ title, icon: Icon }, i) => (
              <button
                key={title}
                aria-current={page === i ? 'step' : undefined}
                disabled={locked || grade.blocked}
                onClick={() => go(i)}
              >
                <Icon />
                {title}
                {i === 1 ? (
                  <span className="count">{file.trail.length}</span>
                ) : i === 4 && state.report && !grade.blocked ? (
                  <span className="count">{state.report.score}</span>
                ) : null}
              </button>
            ))}
          </nav>
          <div className="aside-base">
            <a className="case-switch" tabIndex={pending || locked ? -1 : 0} href={pending || locked ? undefined : '/s3-003'}>
              S3-003 · Register recovery <ChevronRight />
            </a>
            <button {...menu.dialogButton(() => menu.showDialog(guide.current))}>
              <CircleHelp />
              Practice guide
            </button>
            <button {...menu.dialogButton(openRestart)} disabled={locked || frozen || activeConsole || !!error || grade.blocked}>
              <RotateCcw />
              Restart lab
            </button>
            <div className="local">
              <Monitor />
              <div>
                <b>{env ? 'AWS console' : data.awsRegion ? 'AWS verification' : isDemo ? 'Offline demo' : 'Local practice'}</b>
                <small>
                  Attempt {state.attempt} · {data.awsRegion || 'Offline'}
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
              <button disabled={locked || grade.blocked} onClick={() => go(0)}>
                {file.id}
              </button>
              <ChevronRight />
              <strong>{screens[page].title}</strong>
            </div>
            <div className="header-tools">
              {page !== 0 && <CaseTools file={file} state={state} />}
              <div role="status" className="saved">
                {error || grade.blocked ? <X /> : pending ? <Save /> : <Check />}
                {grade.blocked ? 'Reload needed' : error ? 'Unsaved' : pending ? 'Saving…' : isDemo ? 'Temporary demo' : 'Saved locally'}
              </div>
            </div>
          </header>
          <main
            id="main"
            tabIndex={-1}
            className={page === 0 ? 'first-step' : 'working-step'}
            {...stepLabel(file.id, screens[page].title, page === 4 && !!state.report && !grade.blocked)}
          >
            <div className="work-column">
              {grade.notice}
              {page === 4 && !grade.blocked && <ReopenedReport scenario="iam-001" state={state} />}
              <Interrupted key={'backup-' + state.attempt} scenario="iam-001" state={state} file={file}
                reviewWork={page === 3 || env ? undefined : () => go(3)}
                blocked={!!pending || locked || !!error || grade.blocked} viewGrade={() => go(4)} />
              <div className="compact-status" hidden={grade.blocked}>
                <BriefStatus file={file} state={state} />
              </div>
              {!desk.persistent && (
                <small className="bad">
                  Browser storage is unavailable. Your page and notes will reset on reload.
                </small>
              )}
              {error && (
                <div role="alert" className="notice">
                  <div>
                    {error}{' '}
                    <button
                      className="link"
                      onClick={() => download({ scenario: 'iam-001', seed: file.seed, draft }, 'draft')}
                    >
                      Download draft
                    </button>{' '}
                    ·{' '}
                    <ReloadWorkspace path="incident" beforeReload={() => { reloading.current = true }} />
                  </div>
                </div>
              )}
              {env && page !== 3 && (
                <button className="secondary console-banner" disabled={locked} onClick={() => go(3)}>
                  AWS console lab ·{' '}
                  {env.phase === 'idle'
                    ? 'Open setup'
                    : env.phase === 'deleted'
                      ? 'Stack deleted'
                      : env.phase === 'ready'
                        ? 'Active · Check or end lab'
                        : env.phase}
                </button>
              )}
              <div hidden={page === 0 || page === 4}>
                {desk.visit.support !== 'Hard' && <Hints key={state.attempt} file={file} />}
              </div>
              <fieldset
                hidden={grade.blocked}
                disabled={locked || !!error || (frozen && page !== 4)}
                className="screen"
                key={page}
              >
                <Screen
                  {...{
                    file,
                    draft,
                    go,
                    state,
                    busy: locked || frozen,
                    awsRegion: data.awsRegion,
                    deploy,
                    runConsole,
                    awsError,
                    edit: (d: Draft) => update('save', d),
                    validate: () => update('validate', draft),
                  }}
                />
              </fieldset>
            </div>
            {page !== 0 && !grade.blocked && <SideDesk file={file} state={state} />}
          </main>
        </div>
        <IamGuide dialog={guide} page={page} mode={env ? 'console' : data.awsRegion ? 'verify' : 'local'} />
        <dialog ref={dialog} aria-labelledby="dialog-title">
          <div className="row">
            <h2 id="dialog-title">Restart this lab?</h2>
            <button onClick={() => dialog.current?.close()} aria-label="Close dialog">
              <X />
            </button>
          </div>
          <p>{restartNotice()}</p>
          {!env && !data.awsRegion && (
            <RestartChoice incident="iam" repeat={repeat} choose={chooseRepeat} />
          )}
          <div className="group">
            <button className="secondary" onClick={() => dialog.current?.close()}>Cancel</button>
            <button
              className="primary"
              onClick={() => {
                dialog.current?.close()
                update('restart', draft)
              }}
            >
              Start new attempt
            </button>
          </div>
        </dialog>
      </div>
    </DeskContext.Provider>
  )
}

const root = createRoot(document.getElementById('root')!)
if (location.pathname === '/iam-001') {
  document.title = 'IAM-001 · BlueDamLab'
  request<Data>('incident')
    .then((data) => root.render(<App data={data} />))
    .catch(() => root.render(<WorkspaceUnavailable />))
} else if (location.pathname === '/s3-003') {
  document.title = 'S3-003 · BlueDamLab'
  root.render(<Recovery />)
} else if (location.pathname === '/trail-001') {
  document.title = 'TRAIL-001 · BlueDamLab'
  root.render(<Trail />)
} else if (location.pathname === '/kms-001') {
  document.title = 'KMS-001 · BlueDamLab'
  root.render(<Kms />)
} else if (location.pathname === '/handout') {
  document.title = 'Practice handout · BlueDamLab'
  request<Examples>('handout')
    .then(examples => root.render(<Handout examples={examples} />))
    .catch(() => root.render(<WorkspaceUnavailable />))
} else root.render(<Dashboard />)
