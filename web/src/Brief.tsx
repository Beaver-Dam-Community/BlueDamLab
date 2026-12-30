import { useDesk, Guidance } from './Workbench'
import { useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  Clock3,
  FileText,
  FileSearch,
  GitBranch,
  ShieldCheck,
  UserRound,
  Users,
  Database,
  FileKey2,
} from 'lucide-react'
import type { CaseFile, View, Attempt } from './model'

export function Duties({ file }: { file: CaseFile }) {
  return (
    <div className="duties">
      <h2>
        <Users />
        Duty roster
      </h2>
      <table>
        <thead>
          <tr>
            <th>Operation</th>
            {Object.values(file.roles).map((r) => (
              <th key={r}>{r}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.entries(file.operations).map(([d, op]) => (
            <tr key={d}>
              <td>{op.label}</td>
              {Object.keys(file.roles).map((r) => {
                const allow = file.duties[d].includes(r)
                return (
                  <td key={r}>
                    <span className={allow ? 'allow' : 'deny'}>
                      {allow ? <Check /> : null}
                      {allow ? 'Allow' : 'Deny'}
                    </span>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function MapView({ file }: { file: CaseFile }) {
  const [focus, setFocus] = useState('')
  const select = (id: string) => setFocus((prev) => (prev === id ? '' : id))
  const names = Object.keys(file.original.policies)
  return (
    <div className="diagram">
      <div className="eyebrow">
        <GitBranch size={15} /> Environment map
      </div>
      <div className="nodes">
        <div>
          {Object.entries(file.roles).map(([role, name]) => (
            <button key={role} aria-pressed={focus === role} onClick={() => select(role)}>
              <UserRound />
              {name}
            </button>
          ))}
        </div>
        <svg viewBox="0 0 100 120" preserveAspectRatio="none" aria-hidden="true">
          <path d="M0 24 H30 Q50 24 50 44 V76 Q50 96 30 96 H0 M50 60 H100" />
        </svg>
        <button aria-pressed={focus === 'policy'} onClick={() => select('policy')}>
          <FileKey2 />
          IAM policies
        </button>
        <svg viewBox="0 0 100 120" preserveAspectRatio="none" aria-hidden="true">
          <path d="M0 60 H100" />
        </svg>
        <button aria-pressed={focus === 'bucket'} onClick={() => select('bucket')}>
          <Database />
          S3 records
        </button>
      </div>
      <div className="diagram-note" aria-live="polite">
        {focus === 'bucket'
          ? file.bucket +
            ' / ' +
            Object.values(file.operations)
              .map((o) => o.key)
              .join(' · ')
          : focus === 'policy'
            ? names.join(' · ')
            : focus
              ? file.original.assignments[focus].join(' · ')
              : 'Select a node to inspect the original setup.'}
      </div>
    </div>
  )
}

export function Brief({ file, go, state }: View & { state: Attempt }) {
  const { visit } = useDesk()
  return (
    <>
      <div className="heading">
        <div className="kicker">
          <span className="level">{visit.support}</span>
          <span>Identity & access</span>
          <i />
          <span>AWS</span>
        </div>
        <h1>{file.title}</h1>
        <p>
          {file.company} · {file.team} · {file.date}
        </p>
      </div>
      <section className="brief card">
        <div className="ticket">
          <div className="eyebrow">
            <FileText size={16} />
            {file.severity} · {file.ticket}
            <span className="dot" />
            <Clock3 size={14} />
            {file.reported}
          </div>
          <p>{file.brief}</p>
          <button className="primary" onClick={() => go(1)}>
            Open evidence <ArrowRight />
          </button>
        </div>
        {visit.support !== 'Hard' ? (
          <MapView file={file} />
        ) : (
          <div className="pad">
            <h2>Change ticket · {file.handover.id}</h2>
            <p>{file.desk.reason}</p>
            <small>
              {file.handover.window} · Approved by {file.desk.approver}
            </small>
          </div>
        )}
      </section>
      <details className="support-control">
        <summary>Practice settings · {visit.support}</summary>
        <Guidance />
      </details>
      <section className="card pad dispatch">
        <div className="row">
          <h2>
            <Clock3 />
            Shift messages · #dispatch
          </h2>
          <span className="release-tag">
            {file.release} · {state.report?.passed ? 'Ready for handoff' : 'On hold'}
          </span>
        </div>
        <ol>
          {file.messages.map((m) => (
            <li key={m.time}>
              <div>
                <code>{m.time}</code> <small>{m.ref}</small>
              </div>
              <div>
                <b>{m.by}</b>
                <p>{m.body}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>
      <div className="brief-lower">
        <section className="card goals">
          <h2>
            <ShieldCheck />
            Objectives
          </h2>
          {[
            [FileSearch, 'Investigate the shift', 'Cite the request and the IAM changes behind it.'],
            [GitBranch, 'Separate the duties', 'Restore the roster without interrupting operations.'],
            [ShieldCheck, 'Verify the handover', 'Choose a safeguard and test all six decisions.'],
          ].map(([Icon, title, text], i) => {
            const Symbol = Icon as typeof FileSearch
            return (
              <button className="objective" key={i} onClick={() => go(i === 0 ? 1 : 3)}>
                <span>
                  <Symbol />
                </span>
                <span>
                  <b>{String(title)}</b>
                  <small>{String(text)}</small>
                </span>
                <ArrowUpRight />
              </button>
            )
          })}
        </section>
        <section className="card">
          <Duties file={file} />
          <p className="footnote">
            Both desks are back on duty. Temporary coverage ended at {file.handover.end.slice(0, 5)} UTC.
          </p>
        </section>
      </div>
    </>
  )
}
