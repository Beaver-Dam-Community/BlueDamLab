import {
  ArrowRight,
  Check,
  CircleAlert,
  Download,
  FileKey2,
  History,
  Printer,
  RotateCcw,
  ShieldCheck,
  Users,
} from 'lucide-react'
import { useState, useRef } from 'react'
import { Runtime, utc } from './ConsoleDesk'
import { useDesk } from './Workbench'
import { AccessMap } from './Investigation'
import { ServiceReview } from './Desk'
import { Analysis } from './Analysis'
import { ConsolePanel } from './ConsolePanel'
import { AwsCheck } from './AwsCheck'
import type { AwsProps } from './AwsCheck'
import { toggle } from './model'
import type { View, Attempt, Policy, ConsoleAction } from './model'

type Props = View & {
  runConsole: (action: ConsoleAction, minutes?: number) => void
  state: Attempt
  validate: () => void
  busy: boolean
}

function PolicyViewer({ file, draft }: Pick<View, 'file' | 'draft'>) {
  const names = Object.keys(file.original.policies)
  const [name, setName] = useState(names[0])
  const [original, setOriginal] = useState(false)
  const model = original ? file.original : draft.policy
  const roles = Object.keys(file.roles).filter((id) => model.assignments[id].includes(name))
  const statements = model.policies[name].map((duty) => {
    const op = file.operations[duty]
    return {
      Effect: 'Allow',
      Action: 's3:' + op.action,
      Resource: 'arn:aws:s3:::' + file.bucket + '/' + op.key,
    }
  })
  return (
    <details className="card pad preview">
      <summary>Inspect IAM policy JSON</summary>
      <p className="muted">
        Each grant pairs an action with a single object. Compare the two write operations by resource. This
        preview uses fictional objects and stays local.
      </p>
      <label className="field">
        Policy to inspect
        <select value={name} onChange={(e) => setName(e.target.value)}>
          {names.map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </label>
      <label className="radio">
        <input type="checkbox" checked={original} onChange={(e) => setOriginal(e.target.checked)} />
        Show original instead of draft
      </label>
      <p>Assigned to · {roles.map((id) => file.roles[id]).join(', ') || 'No roles'}</p>
      {statements.length > 0 ? (
        <pre>{JSON.stringify({ Version: '2012-10-17', Statement: statements }, null, 2)}</pre>
      ) : (
        <p>No grants. This policy has no document to preview.</p>
      )}
    </details>
  )
}

export function Remedy({
  draft,
  file,
  edit,
  validate,
  busy,
  go,
  state,
  runConsole,
  awsRegion,
  awsError,
}: Props & AwsProps) {
  const names = Object.keys(file.original.policies)
  const { visit } = useDesk()
  const change = (section: keyof Policy, name: string, item: string) => {
    const group = draft.policy[section]
    edit({
      ...draft,
      policy: { ...draft.policy, [section]: { ...group, [name]: toggle(group[name], item) } },
    })
  }
  function matrix(
    title: string,
    section: keyof Policy,
    columns: Record<string, string>,
    rows: Record<string, string>,
  ) {
    return (
      <section className="card pad">
        <h2>
          {section === 'policies' ? <FileKey2 /> : <Users />}
          {title}
        </h2>
        <div className="scroll">
          <table className="matrix">
            <thead>
              <tr>
                <th>{section === 'policies' ? 'Policy' : 'Role'}</th>
                {Object.values(columns).map((label) => (
                  <th key={label}>{label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(rows).map(([name, label]) => (
                <tr key={name}>
                  <th scope="row">{label}</th>
                  {Object.entries(columns).map(([key, col]) => {
                    const selected = draft.policy[section][name].includes(key)
                    const changed = selected !== file.original[section][name].includes(key)
                    return (
                      <td key={key} className={changed ? 'changed' : ''}>
                        <label>
                          <input
                            type="checkbox"
                            aria-label={label + ' / ' + col}
                            checked={selected}
                            onChange={() => change(section, name, key)}
                          />
                          {changed && <small>{selected ? 'Added' : 'Removed'}</small>}
                        </label>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    )
  }
  const policies = Object.fromEntries(names.map((n) => [n, n]))
  return (
    <>
      <div className="heading">
        <h1>Remediation</h1>
        <p>
          Restore the approved duty roster without interrupting operations. Check your evidence before signing
          off.
        </p>
      </div>
      {state.console ? (
        <ConsolePanel env={state.console} region={awsRegion!} file={file} run={runConsole} error={awsError} />
      ) : (
        <>
          <div className="row controls">
            <button className="link" onClick={() => go(2)}>
              Review findings
            </button>
            <button className="secondary" onClick={() => edit({ ...draft, policy: file.original })}>
              <RotateCcw />
              Restore original policy
            </button>
          </div>
          {matrix(
            'Policy actions',
            'policies',
            Object.fromEntries(Object.entries(file.operations).map(([k, v]) => [k, v.label])),
            policies,
          )}
          {matrix('Role assignments', 'assignments', policies, file.roles)}
        </>
      )}
      {(!state.console || state.console.phase === 'ready') && (
        <>
          <section className="card pad">
            <h2>
              <ShieldCheck />
              Next handover
            </h2>
            <fieldset>
              <legend>Which check will catch both lost access and unintended grants?</legend>
              {file.guardrails.map((g) => (
                <label key={g.id} className="radio">
                  <input
                    type="radio"
                    name="guardrail"
                    checked={draft.guardrail === g.id}
                    onChange={() => edit({ ...draft, guardrail: g.id })}
                  />
                  {g.label}
                </label>
              ))}
            </fieldset>
          </section>
          {!state.console && (
            <>
              <PolicyViewer file={file} draft={draft} />
              {visit.support !== 'Hard' && (
                <details className="fold">
                  <summary>Compare permission paths</summary>
                  <AccessMap file={file} current={draft.policy} />
                </details>
              )}
            </>
          )}
          <div className="dock">
            <button className="link" onClick={() => go(2)}>
              Back
            </button>
            {!draft.event || !draft.sources.length || !draft.citations.length ? (
              <small>Findings incomplete</small>
            ) : (
              <small>Six access checks · Five scoring categories</small>
            )}
            <button
              className="primary"
              disabled={busy}
              onClick={state.console ? () => runConsole('grade') : validate}
            >
              {state.console ? 'Check AWS environment' : 'Validate changes'} <ArrowRight />
            </button>
          </div>
        </>
      )}
    </>
  )
}

export function download(value: unknown, name: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = url
  a.download = 'iam-001-' + name + '.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function Debrief({ file, state, draft, go, validate, busy, ...aws }: Props & AwsProps) {
  const { report, history } = state
  const { visit, patch } = useDesk()
  const limited = visit.support === 'Hard' && !report?.passed
  const views = [
    'Overview',
    ...(!limited ? ['Access checks'] : []),
    ...(report?.analysis ? ['Incident report'] : []),
  ]
  const tab = views.includes(visit.view) ? visit.view : 'Overview'
  const choose = (view: string) => {
    patch({ view })
    window.scrollTo(0, 0)
  }
  const decisions = useRef<HTMLDetailsElement>(null)
  const inspect = (id: string) => {
    patch({ view: 'Access checks' })
    requestAnimationFrame(() => {
      if (!decisions.current) return
      decisions.current.open = true
      const target = document.getElementById('decision-' + id)
      target?.focus({ preventScroll: true })
      target?.scrollIntoView({ block: 'center' })
    })
  }
  const passed = report?.checks.filter((c) => c.passed).length
  return (
    <>
      <div className="heading">
        <h1>Incident debrief</h1>
        <p>
          {state.console
            ? report?.console
              ? 'AWS snapshot · ' + utc(report.console.checked)
              : 'Check the environment in Remediation to record a fresh AWS result.'
            : !report
              ? 'Validate your current draft to see the score and evidence.'
              : report.passed
                ? 'All six local checks meet the duty roster. Your incident report is ready.'
                : 'Review the outstanding requirements and revise your draft.'}
        </p>
      </div>
      {!report ? (
        <button className="primary" onClick={state.console ? () => go(3) : validate} disabled={busy}>
          {state.console ? 'Open console lab' : 'Validate current draft'} <ArrowRight />
        </button>
      ) : (
        <>
          {views.length > 1 && (
            <div className="views" role="group" aria-label="Debrief sections">
              {views.map((v) => (
                <button key={v} aria-pressed={v === tab} onClick={() => choose(v)}>
                  {v}
                </button>
              ))}
            </div>
          )}
          <div className="report-view" hidden={tab !== 'Overview'}>
            {!state.console && <AwsCheck {...aws} live={state.live} file={file} />}
            {state.console?.phase === 'ready' && (
              <div className="live-notice">
                <div>
                  <b>AWS resources active</b>
                  <Runtime env={state.console} />
                </div>
                <button
                  className="link"
                  onClick={() => {
                    go(3)
                    requestAnimationFrame(() =>
                      document.getElementById('lab-cleanup')?.scrollIntoView({ block: 'center' }),
                    )
                  }}
                >
                  Manage cleanup <ArrowRight size={14} />
                </button>
              </div>
            )}
            <section className="card score">
              <div className="total">
                <small>
                  {state.console
                    ? report.passed
                      ? 'Resolved on AWS'
                      : 'AWS check'
                    : aws.awsRegion || state.live
                      ? 'Local score'
                      : report.passed
                        ? 'Case resolved'
                        : 'In progress'}
                </small>
                <strong>
                  {report.score}
                  <span> / 100</span>
                </strong>
                <div>{passed} of 6 duties verified</div>
              </div>
              <div className="scores">
                {report.categories.map((c) => (
                  <div key={c.name}>
                    <div className="row">
                      <b>{c.name}</b>
                      <span>
                        {c.points} / {c.max}
                      </span>
                    </div>
                    <progress aria-label={c.name} value={c.points} max={c.max} />
                    {c.hint && visit.support === 'Easy' && (
                      <details className="score-hint">
                        <summary>Review hint</summary>
                        <small>
                          {c.name === 'Containment' &&
                          report.checks.filter((x) => x.required === 'deny' && !x.passed).length === 1
                            ? 'One cross-desk write is still allowed. Inspect that duty below.'
                            : c.hint}
                        </small>
                      </details>
                    )}
                  </div>
                ))}
              </div>
            </section>
            {report.console?.seconds !== undefined && (
              <small>
                Verified in {report.console.seconds}s · AWS {report.console.transport}
              </small>
            )}
            {!limited && <ServiceReview file={file} state={state} inspect={inspect} />}
            {report.passed && !report.analysis && (
              <section className="notice">
                <History />
                <div>
                  <b>Previous grading criteria</b>
                  <p>
                    This saved score predates IAM citations. Add supporting records in Findings and check
                    again to generate a post-incident report.
                  </p>
                  <button className="link" onClick={() => go(2)}>
                    Update findings
                  </button>
                </div>
              </section>
            )}
            {history.length > 0 && (
              <details className="card pad history">
                <summary>Validation history · {history.length}</summary>

                {history.map((h, i) => (
                  <div className="row" key={h.revision}>
                    <span>
                      Run {history.length - i} · {h.time} UTC
                    </span>
                    <b>{h.score} / 100</b>
                  </div>
                ))}
              </details>
            )}
          </div>
          {!limited && (
            <div className="report-view" hidden={tab !== 'Access checks'}>
              <AccessMap file={file} current={draft.policy} snapshot={!!report.console} />
              <details ref={decisions} className="card pad fold">
                <summary>Individual decisions · {passed} of 6 passed</summary>
                <h2>
                  <ShieldCheck />
                  Access decisions
                </h2>
                <div className="decisions">
                  {report.checks.map((c) => (
                    <div
                      id={'decision-' + c.role + '-' + c.duty}
                      tabIndex={-1}
                      key={c.role + c.duty}
                      className="decision"
                    >
                      {c.passed ? (
                        <Check className="good" aria-label="Passed" />
                      ) : (
                        <CircleAlert className="bad" aria-label="Failed" />
                      )}
                      <div>
                        <b>
                          {file.roles[c.role]} · {file.operations[c.duty].label}
                        </b>
                        <small>
                          {c.events.length
                            ? 'Shift log · ' + c.events.join(', ')
                            : 'Unrecorded duty · Checked separately'}
                        </small>
                        <small>Original grants · {c.before.join(', ') || 'None'}</small>
                        {c.s3 && (
                          <small>
                            {c.s3.operation} · {c.s3.key} · {c.s3.response}
                          </small>
                        )}
                        <small>Current grants · {c.after.join(', ') || 'None'}</small>
                      </div>
                      <div>
                        <b className={c.passed ? 'good' : 'bad'}>{c.observed}</b>
                        <small>Required · {c.required}</small>
                      </div>
                    </div>
                  ))}
                </div>
              </details>
            </div>
          )}
          {report.analysis && (
            <div className="report-view" hidden={tab !== 'Incident report'}>
              <Analysis file={file} report={report} state={state} />
            </div>
          )}
          <details className="fold no-print exports">
            <summary>Export and print</summary>

            <div className="group">
              <button
                className="secondary"
                onClick={() =>
                  download(
                    {
                      scenario: 'iam-001',
                      seed: file.seed,
                      attempt: state.attempt,
                      revision: state.revision,
                      draft,
                      report,
                      live: state.live,
                      console: state.console
                        ? { phase: state.console.phase, cleanup: state.console.cleanup }
                        : undefined,
                    },
                    'report',
                  )
                }
              >
                <Download />
                Report
              </button>
              <button className="secondary" onClick={() => download(draft.policy, 'settings')}>
                <Download />
                Policy
              </button>
              <button className="secondary" onClick={() => window.print()}>
                <Printer />
                Print
              </button>
            </div>
          </details>
          <div className="dock no-print">
            <button className="link" onClick={() => go(1)}>
              Revisit evidence
            </button>
            {report.passed && report.analysis && tab !== 'Incident report' ? (
              <button className="primary" onClick={() => choose('Incident report')}>
                Prepare handoff <ArrowRight />
              </button>
            ) : report.passed && state.console ? (
              <button className="primary" onClick={() => go(3)}>
                Manage AWS lab <ArrowRight />
              </button>
            ) : (
              <button className="primary" onClick={() => go(report.categories[0].points === 20 ? 3 : 2)}>
                Review {report.categories[0].points === 20 ? 'policy' : 'findings'} <ArrowRight />
              </button>
            )}
          </div>
        </>
      )}
    </>
  )
}
