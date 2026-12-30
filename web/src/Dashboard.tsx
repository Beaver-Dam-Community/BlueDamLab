import { isDemo, visitStorage } from './visitStorage'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CircleHelp, CircleCheck, Cloud, Monitor, X } from 'lucide-react'
import { Brand } from './Brand'
import { IncidentArt } from './IncidentArt'
import { request } from './model'
import { trailKey } from './Trail'
import { recoveryKey } from './Recovery'
import { visitKey } from './Workbench'
import './dashboard.css'

type Progress = {
  attempt: number
  mode: 'local' | 'verify' | 'aws'
  phase: string
  score: number | null
  edited: boolean
  recheck: boolean
}
type Summary = { iam: Progress & { seed: number }; s3: Progress; trail: Progress & { seed: number } }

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
  s3: {
    id: 'S3-003',
    topic: 'Data recovery',
    title: 'The Last Approved Register',
    task: 'Three versions of a shipping register disagree. Restore the approved file and keep every original for review.',
    steps: ['Briefing', 'Evidence', 'Recovery', 'Debrief'],
  },
}

function lastStep(data: Summary, name: keyof Summary) {
  try {
    const { iam, s3 } = data
    const page =
      name === 'iam'
        ? JSON.parse(visitStorage().getItem(visitKey(iam.mode === 'aws', iam.attempt, iam.seed)) || 'null')
            ?.page
        : name === 'trail'
          ? Number(visitStorage().getItem(trailKey(data.trail)))
          : Number(visitStorage().getItem(recoveryKey(s3.mode, s3.attempt)))
    if (Number.isInteger(page) && page > 0 && page < cases[name].steps.length) return page
  } catch {
    // A browser may block storage. The server still holds the saved draft.
  }
  return 0
}

function Incident({ data, name }: { data: Summary; name: keyof Summary }) {
  const item = cases[name]
  const state = data[name]
  const step = lastStep(data, name)
  const closed = state.phase === 'deleted'
  const active = !['idle', 'local', 'deleted', 'complete', 'error'].includes(state.phase)
  const started = state.edited || step > 0 || active || state.score !== null
  const status = closed
    ? 'Lab ended'
    : state.phase === 'attention'
      ? 'Check AWS cleanup'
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
    <a className={'incident-entry ' + name} href={'/' + item.id.toLowerCase()}>
      <IncidentArt access={name === 'iam'} audit={name === 'trail'} />
      <div className="incident-copy">
        <div className="incident-meta">
          <b>{item.id}</b>
          {item.topic}
        </div>
        <h2>{item.title}</h2>
        <p>{item.task}</p>
        <div className="incident-progress">
          <strong>
            {state.score === 100 && <CircleCheck />}
            {status}
          </strong>
          <span>
            {state.score !== null
              ? 'Last grade ' + state.score + '/100'
              : !closed && step
                ? 'Step ' + (step + 1) + ' · ' + item.steps[step]
                : item.steps.length + ' steps'}
          </span>
        </div>
        {(state.mode !== 'local' || active) && (
          <div className="cloud-mode">
            <Cloud />
            {state.mode === 'local'
              ? 'Previous AWS check'
              : state.mode === 'aws'
                ? 'AWS console'
                : 'Local with AWS verification'}
            {active ? ' · ' + state.phase : ''}
          </div>
        )}
        <div className="incident-open">
          {action}
          <ArrowRight />
        </div>
      </div>
    </a>
  )
}

export function Dashboard() {
  const [data, setData] = useState<Summary>()
  const [error, setError] = useState(false)
  const guide = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    let id = 0
    function refresh() {
      const pending = ++id
      request<Summary>('dashboard')
        .then((result) => {
          if (pending === id) {
            setData(result)
            setError(false)
          }
        })
        .catch(() => {
          if (pending === id) setError(true)
        })
    }
    refresh()
    window.addEventListener('focus', refresh)
    const restore = (e: PageTransitionEvent) => {
      if (e.persisted) refresh()
    }
    window.addEventListener('pageshow', restore)
    return () => {
      id++
      window.removeEventListener('focus', refresh)
      window.removeEventListener('pageshow', restore)
    }
  }, [])
  const cloud = data && (data.iam.mode !== 'local' || data.s3.mode !== 'local')
  const interrupted =
    data && data.iam.mode === 'local' && !['idle', 'complete', 'error'].includes(data.iam.phase)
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
          <h1>Choose an incident</h1>
          <p>Investigate an AWS incident, make a repair and check that the service still works.</p>
        </div>
        {error ? (
          <div className="notice" role="alert">
            Could not read your progress. Check the local server.
            <button className="secondary" onClick={() => location.reload()}>
              Retry
            </button>
          </div>
        ) : data ? (
          <>
            <div className="dashboard-context">
              {interrupted && !cloud ? (
                <>
                  <Cloud /> Review the previous IAM-001 AWS check before leaving. Charges may apply.
                </>
              ) : cloud ? (
                <>
                  <Cloud /> AWS enabled for {data.iam.mode === 'local' ? 'S3-003' : 'IAM-001'} only. Charges
                  may apply. End active labs before stopping the server.
                </>
              ) : (
                <>
                  <Monitor />
                  {isDemo ? 'Offline demo · Temporary workspace' : 'Local practice · No AWS account required'}
                </>
              )}
            </div>
            <div className="incident-list">
              <Incident data={data} name="iam" />
              <Incident data={data} name="s3" />
              {data.trail && <Incident data={data} name="trail" />}
            </div>
            <p className="dashboard-note">
              {isDemo
                ? 'Start with S3-003. Download your report before stopping the demo. Ctrl+C discards demo progress.'
                : 'Start with any incident. Your progress is saved separately on this device.'}
            </p>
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
        <p>
          New to cloud defense? Try S3-003 first. You can compare the files with a signed receipt before
          changing anything.
        </p>
        <ol>
          <li>Read the briefing and look for the first unexpected change in the evidence.</li>
          <li>Make a repair. Keep the records and access that other people still need.</li>
          <li>Run the checks. The debrief explains each point and lets you retry or download a report.</li>
        </ol>
        <p>
          {isDemo
            ? 'This demo uses fictional records and makes no AWS calls. Run python lab.py web to keep your progress between sessions.'
            : 'Local practice uses fictional records. AWS console labs use real resources. Returning here leaves those resources running.'}
        </p>
        <div className="group">
          <button className="primary" onClick={() => guide.current?.close()}>
            Choose an incident
          </button>
        </div>
      </dialog>
    </div>
  )
}
