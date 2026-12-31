import { fromBundle, initialStep, isDemo, isWorksheet, reopened, reopenedCases, visitStorage } from './visitStorage'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CircleHelp, CircleCheck, Cloud, Monitor, X } from 'lucide-react'
import { Brand } from './Brand'
import { openGradeChannel, pageWorkspace, WorkspaceConflict } from './model'
import { ReportPair } from './ReportPair'
import { ProgressDownload } from './ProgressDownload'
import { IncidentArt } from './IncidentArt'
import { hasBackup } from './Interrupted'
import { batchKey } from './BatchLab'
import { recoveryKey } from './Recovery'
import { visitKey } from './Workbench'
import './dashboard.css'

type Progress = {
  attempt: number
  revision?: number
  mode: 'local' | 'verify' | 'aws'
  phase: string
  score: number | null
  edited: boolean
  recheck: boolean
  previousVerification?: boolean
}
type Shift = Progress & { seed: number }
type Summary = { iam: Shift | null; s3: Progress | null; trail?: Shift | null; kms?: Shift | null }
type Snapshot = Summary & { workspace: string }

async function readDashboard(): Promise<Snapshot> {
  const response = await fetch('/api/dashboard', { cache: 'no-store' })
  if (!response.ok) throw new Error('Dashboard unavailable')
  const workspace = pageWorkspace(response)
  return { ...await response.json(), workspace }
}

const cases = {
  iam: {
    id: 'IAM-001',
    topic: 'Identity & access',
    title: 'The Forgotten Permission',
    task: 'A handover gave two teams too much access. Stop each team from editing the other’s files.',
    steps: ['Briefing', 'Evidence', 'Findings', 'Remediation', 'Debrief'],
  },
  trail: {
    id: 'TRAIL-001',
    topic: 'Audit logging',
    title: 'The Missing Audit Trail',
    task: 'A review log has gaps. Restore audit coverage without collecting unrelated activity.',
    steps: ['Briefing', 'Evidence', 'Selectors', 'Debrief'],
  },
  kms: {
    id: 'KMS-001',
    topic: 'Key management',
    title: 'The Backup Key',
    task: 'An unexpected reader opened a record. Limit key use while keeping both backup restores working.',
    steps: ['Briefing', 'Evidence', 'Grants', 'Debrief'],
  },
  s3: {
    id: 'S3-003',
    topic: 'Data recovery',
    title: 'The Last Approved Register',
    task: 'Restore the approved shipping register. Keep all three versions for review.',
    steps: ['Briefing', 'Evidence', 'Recovery', 'Debrief'],
  },
}

function lastStep(data: Snapshot, name: keyof Summary) {
  const { iam, s3, workspace } = data
  if (name === 'trail' || name === 'kms') {
    const shift = data[name]
    return shift ? initialStep(batchKey(name, shift, workspace), routes[name], shift) : 0
  }
  if (name === 's3') {
    return s3 ? initialStep(recoveryKey(s3.mode, s3.attempt, workspace), routes.s3, s3) : 0
  }
  if (!iam) return 0
  try {
    const key = visitKey(iam.mode === 'aws', iam.attempt, iam.seed, workspace)
    const page = JSON.parse(visitStorage().getItem(key) || 'null')?.page
    if (Number.isInteger(page) && page > 0 && page < cases.iam.steps.length) return page
  } catch {
    // A browser may block storage. The server still holds the saved draft.
  }
  return 0
}

const routes = { iam: 'iam-001', s3: 's3-003', trail: 'trail-001', kms: 'kms-001' } as const

function cloudEnabled(data: Snapshot) {
  return [data.iam, data.s3].some(state => state && state.mode !== 'local')
}

function Incident({ data, name }: { data: Snapshot; name: keyof Summary }) {
  const item = cases[name]
  const state = data[name]
  const heading = (
    <>
      <div className="incident-meta">
        <b>{item.id}</b>
        {item.topic}
      </div>
      <h2>{item.title}</h2>
    </>
  )
  const art = <IncidentArt access={name === 'iam'} audit={name === 'trail'} backup={name === 'kms'} />
  if (!state) return (
    <article className={'incident-entry ' + name} aria-label={item.id}>
      {art}
      <div className="incident-copy">
        {heading}
        <p>The local server could not read this attempt. You can still compare downloaded reports.</p>
        {!isDemo && data.workspace && !cloudEnabled(data) && (
          <details className="incident-reports">
            <summary>Recover a saved report</summary>
            List verified checks from local practice in a second terminal.
            <code>python lab.py reports {routes[name]}</code>
            If you used <code>--workspace DIR</code>, include it before <code>reports</code>.
            Follow the printed example to save a new JSON file. This leaves your draft untouched.
          </details>
        )}
        <strong className="incident-progress">Progress unavailable</strong>
      </div>
    </article>
  )
  const step = lastStep(data, name)
  const closed = state.phase === 'deleted'
  const active = !['idle', 'local', 'deleted', 'complete', 'error'].includes(state.phase)
  const backup = state.mode === 'local' && !active && !closed && hasBackup(routes[name], state.attempt, data.workspace)
  const started = state.edited || step > 0 || active || state.score !== null
  const status = closed
    ? 'Lab ended'
    : state.phase === 'attention'
      ? 'Check AWS cleanup'
      : state.previousVerification
        ? 'Review AWS check'
        : state.recheck
          ? 'Recheck needed'
          : state.score === 100
            ? 'Passed'
            : started
              ? 'In progress'
              : 'Not started'
  const action = closed
    ? 'View attempt'
    : active
      ? 'Return to lab'
      : state.score === 100
        ? 'Review incident'
        : started
          ? 'Resume incident'
          : 'Start incident'
  return (
    <a className={'incident-entry ' + name} tabIndex={0} href={'/' + routes[name]}>
      {art}
      <div className="incident-copy">
        {heading}
        <p>{item.task}</p>
        <div className="incident-progress">
          <strong>
            {state.score === 100 && !backup && <CircleCheck />}
            {backup ? 'Browser backup' : status}
          </strong>
          <span>
            {state.score !== null
              ? 'Last grade ' + state.score + '/100'
              : !closed && step
                ? 'Step ' + (step + 1) + ' · ' + item.steps[step]
                : item.steps.length + ' steps'}
          </span>
        </div>
        {(state.mode !== 'local' || active || state.previousVerification) && (
          <div className="cloud-mode">
            <Cloud />
            {state.mode === 'local'
              ? 'Previous AWS check'
              : state.mode === 'aws'
                ? 'AWS console'
                : 'Local with AWS verification'}
            {active || state.previousVerification ? ' · ' + state.phase : ''}
          </div>
        )}
        <div className="incident-open">
          {backup ? 'Review interrupted work' : action}
          <ArrowRight />
        </div>
      </div>
    </a>
  )
}

export function Dashboard() {
  const [data, setData] = useState<Snapshot>()
  const [error, setError] = useState<'offline' | 'changed'>()
  const original = useRef<string | undefined>(undefined)
  const guide = useRef<HTMLDialogElement>(null)
  const [retry, refreshStatus] = useState(0)
  const [reading, setReading] = useState(false)
  useEffect(() => {
    let id = 0
    function refresh() {
      const pending = ++id
      setReading(true)
      readDashboard()
        .then((result) => {
          if (pending !== id) return
          original.current ??= result.workspace
          if (original.current !== result.workspace) {
            setError('changed')
            return
          }
          setData(result)
          setError(undefined)
        })
        .catch(reason => {
          if (pending !== id) return
          if (reason instanceof WorkspaceConflict) setError('changed')
          else setError(previous => previous || 'offline')
        })
        .finally(() => {
          if (pending === id) setReading(false)
        })
    }
    refresh()
    window.addEventListener('focus', refresh)
    const visible = () => {
      if (!document.hidden) refresh()
    }
    document.addEventListener('visibilitychange', visible)
    const restore = (e: PageTransitionEvent) => {
      if (e.persisted) refresh()
    }
    window.addEventListener('pageshow', restore)
    return () => {
      id++
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', visible)
      window.removeEventListener('pageshow', restore)
    }
  }, [retry])
  const workspace = error === 'changed' ? undefined : data?.workspace
  useEffect(() => {
    if (!workspace) return
    const channel = openGradeChannel(workspace)
    if (!channel) return
    // Messages only trigger a fresh read. Never take grades or drafts from another tab.
    channel.onmessage = ({ data }) => {
      if (!document.hidden && ['incident', 'recovery', 'trail', 'kms'].includes(data)) {
        refreshStatus(value => value + 1)
      }
    }
    return () => channel.close()
  }, [workspace])

  const cloud = data && cloudEnabled(data)
  const interrupted =
    data?.iam?.mode === 'local' && !['idle', 'complete', 'error'].includes(data.iam.phase)
  const missing = data ? (Object.keys(cases) as (keyof Summary)[]).filter(name => data[name] === null) : []
  const attempts = data && {
    ...(data.s3 && { 's3-003': data.s3 }),
    ...(data.iam && { 'iam-001': data.iam }),
    ...(data.trail && { 'trail-001': data.trail }),
    ...(data.kms && { 'kms-001': data.kms }),
  }
  const canDownload = !cloud && attempts && (isDemo
    ? !missing.length && Object.values(attempts).some(item => item.score !== null || item.recheck)
    : Object.values(attempts).some(item => item.edited || item.attempt > 1))
  const retryButton = (
    <button className="secondary" disabled={reading} onClick={() => refreshStatus(value => value + 1)}>
      {reading ? 'Reading…' : error === 'changed' ? 'Check original' : 'Retry'}
    </button>
  )
  if (error === 'changed') {
    return (
      <main className="workspace-unavailable">
        <h1>Workspace changed</h1>
        <p role="alert">
          Another lab is running at this address.
          {isDemo
            ? ' Open it to see the current incidents and how progress is saved.'
            : ' To continue your previous work, restart the original workspace here and choose Check original.'}
        </p>
        <div className="group">
          <button className="primary" onClick={() => location.reload()}>Open new lab</button>
          {!isDemo && retryButton}
        </div>
      </main>
    )
  }
  return (
    <div className="dashboard">
      <header>
        <div className="dashboard-bar">
          <Brand />
          <button onClick={() => guide.current?.showModal()}>
            <CircleHelp /> How it works
          </button>
        </div>
      </header>
      <main>
        <div className="dashboard-title">
          <h1>{isWorksheet ? 'Same score, different repairs' : fromBundle ? 'Continue your demo' : 'Choose an incident'}</h1>
          <p>
            {isWorksheet
              ? 'Compare repairs A and B, then improve B. Download reports before Ctrl+C clears the demo.'
              : fromBundle
              ? 'Reopened from ZIP · ' + reopenedCases.join(', ').toUpperCase() + '. Download reports before Ctrl+C.'
              : isDemo
              ? (reopened || !data?.s3 || error ? 'Download reports before Ctrl+C clears your progress.' :
                'Start with S3-003. Download reports before Ctrl+C clears your progress.')
              : 'Investigate an AWS incident, fix it and test the service.'}
          </p>
        </div>
        {error ? (
          <div className="notice" role="alert">
            Could not read your progress. Check the local server.
            {retryButton}
          </div>
        ) : data ? (
          <>
            <div className="dashboard-context">
              {isWorksheet ? (
                <>
                  <Monitor /> Offline worksheet · Temporary workspace
                  <a href="/handout" tabIndex={0} className="handout-link" target="_blank" rel="noopener"
                    aria-label="Print handout (opens in a new tab)">
                    Print handout
                  </a>
                </>
              ) : interrupted && !cloud ? (
                <>
                  <Cloud /> Review the previous IAM-001 AWS check before leaving. Charges may apply.
                </>
              ) : cloud ? (
                <>
                  <Cloud /> AWS enabled for {data.iam?.mode === 'local' ? 'S3-003' : 'IAM-001'} only. Charges
                  may apply. End active labs before stopping the server.
                </>
              ) : missing.includes('iam') && !isDemo ? (
                <>
                  <Cloud /> Previous IAM-001 AWS check status unknown. Check any outstanding cleanup.
                </>
              ) : (
                <>
                  <Monitor />
                  {isDemo ? 'Offline demo · Temporary workspace' : 'Local practice · No AWS account required'}
                </>
              )}
            </div>
            {data.workspace && !cloud && (
              <ReportPair
                key={data.workspace}
                workspace={data.workspace}
                attempts={attempts && Object.keys(attempts).length ? attempts : undefined}
              />
            )}
            {missing.length > 0 && (
              <div className="notice" role="alert">
                <span>
                  Could not read {missing.map(name => cases[name].id).join(', ')}.{' '}
                  {isDemo ? 'Keep this demo running and retry.' : 'Keep the original workspace and retry.'}
                </span>
                {retryButton}
              </div>
            )}
            <div className="incident-list">
              <Incident data={data} name={isDemo ? 's3' : 'iam'} />
              <Incident data={data} name={isDemo ? 'iam' : 's3'} />
              {data.trail !== undefined && <Incident data={data} name="trail" />}
              {data.kms !== undefined && <Incident data={data} name="kms" />}
            </div>
            {canDownload && data.workspace && attempts ? (
              <ProgressDownload workspace={data.workspace} attempts={attempts} refresh={() => refreshStatus(value => value + 1)} />
            ) : !isDemo && !missing.length && (
              <p className="dashboard-note">Start with any incident. Your progress is saved separately on this device.</p>
            )}
          </>
        ) : (
          <p role="status">Reading saved attempts…</p>
        )}
      </main>
      <dialog ref={guide} aria-labelledby="guide-title">
        <div className="row">
          <h2 id="guide-title">How the lab works</h2>
          <button aria-label="Close guide" onClick={() => guide.current?.close()}>
            <X />
          </button>
        </div>
        {isWorksheet && (
          <p>
            In each incident, the first two checks are examples. Compare them in Workspace history, open
            the incident and change the second repair. When you return, compare your check with repair B.
          </p>
        )}
        {fromBundle && (
          <p>
            The latest graded answers for {reopenedCases.join(', ').toUpperCase()} start a new history here.
            Open a card to review the grade and retry. Keep the original ZIP for earlier checks.
          </p>
        )}
        {!isWorksheet && !reopened && data?.s3 && !error && (
          <p>
            New to cloud defense? Try S3-003 first. You can compare the files with a signed receipt before
            changing anything.
          </p>
        )}
        <ol>
          <li>Read the briefing and look for the first unexpected change in the evidence.</li>
          <li>Make a repair. Keep the records and access that other people still need.</li>
          <li>Run the checks. The debrief explains each point and lets you retry or download a report.</li>
        </ol>
        <p>
          {isDemo
            ? 'This demo uses fictional records and makes no AWS calls. Ctrl+C discards demo progress. Use Download demo reports below the cards before stopping or restarting. Run python lab.py web to keep your progress between sessions.'
            : 'Local practice uses fictional records. AWS console labs use real resources. Returning here leaves those resources running.'}
        </p>
        {data?.workspace && !error && !isDemo && !cloud && (
          <p>
            Saved answers follow your workspace. To recover unsent edits, use the same browser profile
            and address. If you restart the server, use <code>--port {location.port || '80'}</code> with the same workspace.
          </p>
        )}
        <div className="group">
          <button className="primary" onClick={() => guide.current?.close()}>
            Choose an incident
          </button>
        </div>
      </dialog>
    </div>
  )
}
