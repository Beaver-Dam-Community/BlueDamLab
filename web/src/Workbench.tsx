import { isBaseline, isDemo, workspaceKey, visitStorage } from './visitStorage'
import { createContext, useContext, useEffect, useMemo, useState, useRef } from 'react'
import { Clock3, NotebookPen, Users, X, Radio, ChevronDown } from 'lucide-react'
import type { Attempt, CaseFile, Data } from './model'
import type { ConsoleVisit } from './ConsoleDesk'
import { Duties } from './Brief'
import { empty, restoreVisit, type Visit } from './iamVisit'

export const visitKey = (console: boolean, attempt: number, seed: number, workspace?: string) =>
  workspaceKey(['iam001', 'v1', console ? 'console' : 'local', attempt, seed].join('/'), workspace)
const keyFor = (file: CaseFile, state: Attempt) => visitKey(!!state.console, state.attempt, file.seed)
export function useVisit(data: Data, file: CaseFile, state: Attempt) {
  const [visit, set] = useState<Visit>(() => {
    try {
      const raw = visitStorage().getItem(keyFor(data.case, data.state))
      if (raw !== null) return restoreVisit(raw)
    } catch {
      /* Browser storage can be disabled. */
    }
    return isBaseline('iam-001', data.state) ? { ...empty(), page: 4, opened: true } : empty()
  })
  const last = useRef(visit)
  const [persistent, persist] = useState(true)
  const patch = (update: Partial<Visit>) => set((v) => ({ ...v, ...update }))
  const reset = () => set(empty())
  useEffect(() => {
    try {
      const storage = visitStorage()
      const key = keyFor(file, state)
      const current = storage.getItem(key)
      const outgoing = { ...visit }
      if (current !== null) {
        try {
          const saved = restoreVisit(current)
          // A tab changing a filter or a step must not put its older copy of
          // another tab's writing back into storage. Empty strings count too.
          for (const field of ['note', 'handoff', 'reflection'] as const) {
            if (visit[field] === last.current[field]) outgoing[field] = saved[field]
          }
        } catch {
          // If even the structure is unreadable, preserve the original text
          // before replacing the entry. A full store fails before that write.
          storage.setItem(key + '/unreadable/' + crypto.randomUUID(), current)
        }
      }
      storage.setItem(key, JSON.stringify(outgoing))
      last.current = outgoing
      if (visit.note !== outgoing.note || visit.handoff !== outgoing.handoff || visit.reflection !== outgoing.reflection) {
        set(v => v === visit ? outgoing : v)
      }
      persist(true)
    } catch {
      persist(false)
    }
  }, [visit, state.attempt, file.seed, !!state.console])
  useEffect(() => {
    if (state.report?.passed && !visit.finished) patch({ finished: Date.now() })
    if (!state.report?.passed && visit.finished) patch({ finished: 0 })
  }, [!!state.report?.passed, visit.finished])
  // Keep account-specific links and assertions in memory only, scoped to the running deployment.
  const env = state.console
  const scope = [state.attempt, env?.stack, env?.region, env?.accountSuffix, env?.phase === 'deleted'].join(
    '/',
  )
  const [active, setActive] = useState<{ scope: string; value: ConsoleVisit }>({ scope, value: {} })
  const session: ConsoleVisit = active.scope === scope ? active.value : {}
  const updateSession = (change: Partial<ConsoleVisit>) =>
    setActive((prev) => ({ scope, value: { ...(prev.scope === scope ? prev.value : {}), ...change } }))
  return { visit, patch, reset, persistent, session, updateSession }
}
export const DeskContext = createContext<ReturnType<typeof useVisit> | null>(null)
export const useDesk = () => useContext(DeskContext)!

export function Guidance() {
  const { visit, patch } = useDesk()
  return (
    <section className="support">
      <b>Investigation support</b>
      <div className="segments">
        {(['Easy', 'Medium', 'Hard'] as const).map((s) => (
          <button key={s} aria-pressed={visit.support === s} onClick={() => patch({ support: s })}>
            {s}
          </button>
        ))}
      </div>
      <small>
        {visit.support === 'Easy'
          ? 'Three clues. The final clue unlocks optional path tracing.'
          : visit.support === 'Medium'
            ? 'One clue and a manual graph. Inspect policy JSON to investigate.'
            : 'Independent investigation with no clues or graph before resolution. Feedback is limited to scores.'}{' '}
        Scoring stays the same.
      </small>
    </section>
  )
}

function Elapsed({ file }: { file: CaseFile }) {
  const utcMinute = (clock: string) => Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3, 5))
  const atOpen = utcMinute(file.messages[file.messages.length - 1].time) - utcMinute(file.reported)
  const { visit } = useDesk()
  const [time, now] = useState(Date.now)
  useEffect(() => {
    if (visit.finished) return
    const id = setInterval(() => now(Date.now()), 1000)
    return () => clearInterval(id)
  }, [visit.finished])
  const seconds = Math.max(0, atOpen * 60 + Math.floor(((visit.finished || time) - visit.started) / 1000))
  return (
    <span className="elapsed" title="Time since the fictional report, including breaks. No time penalty.">
      <Clock3 /> Scenario T+{Math.floor(seconds / 60)}m {String(seconds % 60).padStart(2, '0')}s
    </span>
  )
}
export function BriefStatus({ file, state }: { file: CaseFile; state: Attempt }) {
  const { visit } = useDesk()
  const { draft, report } = state
  const hasEvidence = !!draft.event
  const hasFindings = hasEvidence && draft.sources.length > 0 && draft.citations.length > 0
  const steps = [
    visit.opened || hasEvidence || !!report,
    hasEvidence,
    hasFindings,
    !!report,
    !!report?.passed,
  ]
  const percent = report?.passed ? 100 : steps.filter(Boolean).length * 20
  const services = report?.checks.filter((c) => c.required === 'allow' && !c.passed).length || 0
  const failed = report?.checks.filter((c) => !c.passed).length || 0
  const message = report?.passed
    ? ['Amir Shah', 'Controls verified. Prepare a closeout summary for the shift lead.']
    : report && visit.support === 'Hard'
      ? ['Maya Chen', 'Review the scorecard before signing off.']
      : services
        ? ['Amir Shah', 'A required duty is unavailable. Restore service before sign-off.']
        : failed
          ? ['Maya Chen', 'Required duties work. Review the remaining out-of-scope access.']
          : report
            ? ['Maya Chen', 'Access checks passed. Review your evidence and the handover requirements.']
            : hasFindings
              ? ['Amir Shah', 'Findings drafted. Review all sources and citations before submitting.']
              : hasEvidence
                ? [
                    'Noah Reed',
                    'I found the change receipts. Check the policy history against the selected request.',
                  ]
                : ['Lena Park', 'The latest save needs review. Compare the ticket with the object versions.']
  return (
    <section className="incident-line" aria-label="Incident status">
      <div className="incident-top">
        <b>{file.ticket}</b>
        <span className={report?.passed ? 'good' : 'hold'}>
          {report?.passed
            ? 'Ready for handoff'
            : services && visit.support !== 'Hard'
              ? 'Service disrupted'
              : 'Release on hold'}
        </span>
        <Elapsed file={file} />
      </div>
      <div
        className="case-meter"
        aria-label="Investigation progress"
        role="progressbar"
        aria-valuenow={percent}
        aria-valuetext={
          report?.passed ? 'Verified' : report ? 'Checked, review your score' : 'Draft progress, ungraded'
        }
        aria-valuemin={0}
        aria-valuemax={100}
      >
        {steps.map((_, i) => (
          <i key={i} className={i < percent / 20 ? 'done' : ''} />
        ))}
      </div>
      <small className="milestone">
        {report
          ? report.passed
            ? 'Verified · 6/6 checks passed'
            : 'Checked · review your score'
          : 'Draft progress · ungraded'}
      </small>
      <div className="dispatch-line" aria-live="polite">
        <Radio />
        <div>
          <b>{message[0]}</b> · {message[1]}
        </div>
      </div>
    </section>
  )
}

function EarlierNotes({ attempt, seed }: { attempt: number; seed: number }) {
  const legacy = useMemo(() => {
    const old = visitKey(false, attempt, seed, '')
    if (old === visitKey(false, attempt, seed)) return
    try {
      const saved = JSON.parse(visitStorage().getItem(old) || 'null')
      const fields = { Notes: saved?.note, Handoff: saved?.handoff, Reflection: saved?.reflection }
      return Object.entries(fields).filter(([, value]) => typeof value === 'string' && value.trim())
    } catch {
      return
    }
  }, [attempt, seed])
  if (!legacy?.length) return null
  return (
    <details className="earlier-notes no-print">
      <summary>Earlier browser notes</summary>
      <small>These notes predate workspace labels and may belong to another folder. Copy only what you need.</small>
      {legacy.map(([name, text]) => (
        <div key={name} className="clip">
          <b>{name}</b>
          <p>{text}</p>
        </div>
      ))}
    </details>
  )
}

function Notes({ file, state }: { file: CaseFile; state: Attempt }) {
  const { visit, patch, persistent } = useDesk()
  const selected = file.trail.filter(
    (e) => e.id === state.draft.event || state.draft.citations.includes(e.id),
  )
  return (
    <div className="notebook">
      <b>Evidence saved · {selected.length}</b>
      {selected.map((e) => (
        <div className="clip" key={e.id}>
          <code>
            {e.id} · {e.time}
          </code>
          <small>
            {e.action} · {e.policy || e.record.requestParameters.key || e.target}
          </small>
        </div>
      ))}
      {!selected.length && <small>Selected requests and IAM citations appear here.</small>}
      <label>
        Case notes
        <textarea
          placeholder="What changed? What still needs checking?"
          value={visit.note}
          maxLength={2400}
          onChange={(e) => patch({ note: e.target.value })}
        />
      </label>
      <small>
        {persistent
          ? isDemo
            ? 'Notes stay in this demo tab. Excluded from reports.'
            : 'Saved in this browser. Excluded from reports.'
          : 'Browser storage unavailable. Notes last until reload.'}
      </small>
      {!isDemo && !state.console && <EarlierNotes attempt={state.attempt} seed={file.seed} />}
    </div>
  )
}
export function CaseTools({ file, state }: { file: CaseFile; state: Attempt }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [notes, setNotes] = useState(false)
  function show(n: boolean) {
    setNotes(n)
    dialog.current?.showModal()
  }
  return (
    <>
      <div className="tool-row">
        <button className="link" onClick={() => show(false)} aria-label="Review duty roster">
          <Users />
          Duty roster
        </button>
        <button className="link" onClick={() => show(true)}>
          <NotebookPen />
          Case notes
        </button>
      </div>
      <dialog ref={dialog} className="case-dialog" aria-label={notes ? 'Case notes' : 'Duty roster'}>
        <button className="close-tools" aria-label="Close panel" onClick={() => dialog.current?.close()}>
          <X />
        </button>
        {notes ? (
          <>
            <h2>
              <NotebookPen />
              Case notes
            </h2>
            <Notes file={file} state={state} />
          </>
        ) : (
          <>
            <Duties file={file} />
            <p>
              {file.handover.id} · {file.handover.window}
            </p>
            <small>{file.desk.exit}</small>
          </>
        )}
      </dialog>
    </>
  )
}
export function SideDesk({ file, state }: { file: CaseFile; state: Attempt }) {
  return (
    <div className="side-desk">
      <BriefStatus file={file} state={state} />
      <details open>
        <summary>
          <Users />
          Duty roster
          <ChevronDown />
        </summary>
        <Duties file={file} />
        <small>
          {file.handover.id} · {file.handover.window}
        </small>
      </details>
      <details open>
        <summary>
          <NotebookPen />
          Case notes
          <ChevronDown />
        </summary>
        <Notes file={file} state={state} />
      </details>
    </div>
  )
}
