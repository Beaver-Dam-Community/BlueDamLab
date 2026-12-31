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
import { AccessMap, grants } from './Investigation'
import { ServiceReview } from './Desk'
import { Analysis } from './Analysis'
import { VerifyReport } from './VerifyReport'
import { downloadJson } from './downloadJson'
import { CheckChanges } from './CheckChanges'
import { HandoffPractice } from './HandoffPractice'
import { GradeReview, reviewItem } from './GradeReview'
import { ConsolePanel } from './ConsolePanel'
import { AwsCheck } from './AwsCheck'
import { isDemo } from './visitStorage'
import type { AwsProps } from './AwsCheck'
import { toggle } from './model'
import type { View, Attempt, Policy, ConsoleAction, CaseFile, Report } from './model'

type Props = View & {
  runConsole: (action: ConsoleAction, minutes?: number) => void
  state: Attempt
  validate: () => void
  busy: boolean
}

function focusGrant(section: keyof Policy, row: string, column: string) {
  const input = document.getElementById(grantId(section, row, column))
  input?.focus({ preventScroll: true })
  input?.scrollIntoView({ block: 'center', inline: 'center' })
}

function grantId(section: keyof Policy, row: string, column: string) {
  return ['draft', section, row, column].join(':')
}

function DutyPreview({ file, draft }: Pick<View, 'file' | 'draft'>) {
  const [role, setRole] = useState(Object.keys(file.roles)[0])
  const [duty, setDuty] = useState(Object.keys(file.operations)[0])
  const original = grants(file.original, role, duty)
  const current = grants(draft.policy, role, duty)
  const paths = [...new Set([...current, ...original])]
  const required = file.duties[duty].includes(role)
  const operation = file.operations[duty]
  return (
    <details className="card pad duty-preview">
      <summary>Check a single duty</summary>
      <p className="muted">
        Pick a role and an operation. The draft allows the request if any assigned policy grants it.
        This preview stays local and does not record a grade.
      </p>
      <div className="duty-picker">
        <label className="field">
          Role to check
          <select value={role} onChange={e => setRole(e.target.value)}>
            {Object.entries(file.roles).map(([id, text]) => <option key={id} value={id}>{text}</option>)}
          </select>
        </label>
        <label className="field">
          Operation to check
          <select value={duty} onChange={e => setDuty(e.target.value)}>
            {Object.entries(file.operations).map(([id, op]) => <option key={id} value={id}>{op.label}</option>)}
          </select>
        </label>
      </div>
      <div aria-live="polite" aria-atomic="true" className="duty-effect">
        <code>s3:{operation.action} · {operation.key}</code>
        <p>
          Roster · <strong>{required ? 'Allow' : 'Deny'}</strong> · Draft ·{' '}
          <strong>{current.length ? 'Allow' : 'Deny'}</strong>
        </p>
        <p>{required === Boolean(current.length)
          ? 'This duty matches the roster. Check the other duties before signing off.'
          : required
            ? 'The role needs this operation, but no assigned policy grants it.'
            : 'The role can still perform a duty outside its roster.'}</p>
      </div>
      {paths.length === 0 && <small>No policy grants this duty in either version.</small>}
      {paths.map(name => {
        const assigned = draft.policy.assignments[role].includes(name)
        const enabled = draft.policy.policies[name].includes(duty)
        const status = current.includes(name)
          ? original.includes(name) ? 'Still grants access' : 'Now grants access'
          : !assigned && !enabled ? 'Assignment and action removed'
          : !assigned ? 'Assignment removed' : 'Action removed'
        return (
          <div key={name} className="duty-route">
            <div><strong>{name}</strong><small>{status}</small></div>
            <div className="group">
              <button className="link" aria-label={'Find assignment for ' + name}
                onClick={() => focusGrant('assignments', role, name)}>Find assignment</button>
              <button className="link" aria-label={'Find action in ' + name}
                onClick={() => focusGrant('policies', name, duty)}>Find action</button>
            </div>
          </div>
        )
      })}
    </details>
  )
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
                            id={grantId(section, name, key)}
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
          {visit.support === 'Easy' && <DutyPreview file={file} draft={draft} />}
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
  downloadJson(value, 'iam-001-' + name + '.json')
}

// The interactive diagram and closed disclosures cannot convey a saved
// decision on paper. Read the same grade, including unobserved duties.
function PrintedChecks({ file, report }: { file: CaseFile; report: Report }) {
  return (
    <section className="paper-only printed-checks">
      <h2>Access checks</h2>
      <table>
        <thead>
          <tr>
            <th>Role and duty</th>
            <th>Original grants</th>
            <th>Current grants</th>
            <th>Required</th>
            <th>Observed</th>
            <th>Result</th>
          </tr>
        </thead>
        <tbody>
          {report.checks.map((c) => (
            <tr key={c.role + c.duty}>
              <th scope="row">
                {file.roles[c.role]}<br />{file.operations[c.duty].label}
                <small>{c.events.length ? c.events.join(', ') : 'Checked separately'}</small>
              </th>
              <td>{c.before.join(', ') || 'None'}</td>
              <td>{c.after.join(', ') || 'None'}</td>
              <td>{c.required}</td>
              <td>{c.observed}{c.s3 && <small>{c.s3.response}</small>}</td>
              <td><b>{c.passed ? 'Pass' : 'Fail'}</b></td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

function AccessHandoff({ file, report }: { file: CaseFile; report: Report }) {
  const removed = report.checks.find(row => row.observed === 'deny' && row.before.length)
  if (!removed) return null
  const retained = report.checks.find(row => row.role === removed.role &&
    row.observed === 'allow' && file.operations[row.duty].action === 'PutObject')
  if (!retained) return null
  const role = file.roles[removed.role]
  const blocked = file.operations[removed.duty].key
  const kept = file.operations[retained.duty].key
  return (
    <HandoffPractice claims={[
      {
        statement: role + ' can still write ' + kept + '.',
        verdict: 'Supported',
        evidence: 'The PutObject check on ' + kept + ' was allowed through ' + retained.after.join(' and ') + '.',
      },
      {
        statement: 'No role outside this roster can write ' + blocked + '.',
        verdict: 'Unknown',
        evidence: 'These six checks cover the two rostered roles. Other roles have no test results here.',
      },
      {
        statement: 'At least one original grant still lets ' + role + ' write ' + blocked + '.',
        verdict: 'Contradicted',
        evidence: 'The earlier grants came from ' + removed.before.join(' and ') +
          '. The repaired policy denied this write.',
      },
    ]} />
  )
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
  const reportLabel = report && !state.console && !state.live && !report.console
    ? `local-report-a${state.attempt}-r${state.revision}-score${report.score}`
    : 'report'
  const snapshot = {
    scenario: 'iam-001',
    seed: file.seed,
    attempt: state.attempt,
    revision: state.revision,
    draft,
    report,
    live: state.live,
    console: state.console ? { phase: state.console.phase, cleanup: state.console.cleanup } : undefined,
  }
  return (
    <>
      <div className="heading iam-debrief">
        {report && (
          <div className="paper-only paper-id">
            BlueDamLab · {file.id} · {file.ticket} · Attempt {state.attempt} · Revision {state.revision}
            {history[0] && ' · ' + history[0].time + ' UTC'}
          </div>
        )}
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
            {!state.console && !isDemo && <AwsCheck {...aws} live={state.live} file={file} />}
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
                <GradeReview report={report} aws={!!report.console} />
              </div>
              <div className="scores">
                {report.categories.map((c) => (
                  <div key={c.name} {...reviewItem(c)}>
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
            {!state.console && !state.live && !limited && (
              <CheckChanges scenario="iam-001" state={state} previous={history[1]} />
            )}
            {report.passed && !report.console && !state.console && !state.live &&
              <AccessHandoff key={state.revision} file={file} report={report} />}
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
              <PrintedChecks file={file} report={report} />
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
              <button className="secondary" onClick={() => download(snapshot, reportLabel)}>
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
            <VerifyReport snapshot={snapshot} />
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
