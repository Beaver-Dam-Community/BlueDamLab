import { useState } from 'react'
import { CircleCheck, CircleX, Download, Printer } from 'lucide-react'
import { CheckChanges } from './CheckChanges'
import { downloadJson } from './downloadJson'
import { KmsFileHelp } from './KmsFileHelp'
import { GradeReview, reviewItem } from './GradeReview'
import { HandoffPractice } from './HandoffPractice'
import { Decision, Labels } from './KmsReceipt'
import { grantIds, grantScope, snapshot, type Grade, type KeyShift } from './kmsModel'
import { KmsHistory } from './KmsHistory'
import { KmsEffects } from './KmsEffects'
import { VerifyReport } from './VerifyReport'

function KmsHandoff({ report }: { report: Grade }) {
  const part = report.results.find(row => row.duty === 'part')!
  const other = report.results.find(row => row.duty === 'manifest')!
  const retry = report.results.find(row => row.duty === 'retry')!
  return <HandoffPractice claims={[
    {
      statement: 'Restore opened the incremental backup in this batch.',
      verdict: 'Supported',
      evidence: part.id + ' opened with Part=' + part.context.Part + ' as well as the required desk and record type.',
    },
    {
      statement: 'Restore could also open the manifest with this plan.',
      verdict: 'Contradicted',
      evidence: other.id + ' was denied. The manifest shares the desk but has a different Kind.',
    },
    {
      statement: 'The missing Part in ' + retry.id + ' was caused by a software update.',
      verdict: 'Unknown',
      evidence: 'The receipt shows different stored and requested labels. It does not explain why the caller omitted Part.',
    },
  ]} />
}

function explain(id: string) {
  const details = document.getElementById('receipt-' + id)
  if (!(details instanceof HTMLDetailsElement)) return
  details.open = true
  details.querySelector('summary')?.focus({ preventScroll: true })
  const receipt = details.closest('.km-verified') ?? details
  const target = receipt.clientHeight < window.innerHeight - 130 ? receipt : details
  target.scrollIntoView({ block: 'center' })
}

function ReceiptExplanation({ s, id }: { s: KeyShift; id: string }) {
  const explanation = s.explanations[id]
  return (
    <details id={'receipt-' + id} className="km-trace no-print">
      <summary>Explain {id}</summary>
      <div>
        {explanation.paths.map(({ grant, matched, detail }) => (
          <div className="km-path" key={grant}>
            <b>{s.grants[grant]}</b>
            <span data-match={matched}>{matched ? 'Matched' : 'No match'}</span>
            <span>{detail}</span>
          </div>
        ))}
        <p>{explanation.result}</p>
      </div>
    </details>
  )
}

function PrintHeading({ s, title }: { s: KeyShift; title: string }) {
  return (
    <div className="paper-only km-report-head">
      <b>BlueDamLab · KMS-001 · {s.desk}</b>
      <span>Attempt {s.attempt} · Revision {s.revision} · {title}</span>
    </div>
  )
}

function PrintFinding({ s }: { s: KeyShift }) {
  const cited = s.baseline.find(row => row.id === s.draft.event)
  const grant = s.draft.grant
  return (
    <section className="paper-only km-paper-finding">
      <h2>Original evidence submitted</h2>
      <dl className="km-roles">
        <div><dt>Receipt</dt><dd>{cited
          ? <>{cited.id} · {cited.time} UTC · {cited.actor} · {cited.operation} · {cited.outcome}
            <Labels labels={cited.context} />
            {cited.stored.Part && !cited.context.Part && <small>Stored copy also requires Part={cited.stored.Part}</small>}</>
          : 'None selected'}</dd></div>
        <div><dt>Grant</dt><dd>{grant
          ? [s.grants[grant], s.starter[grant] ? 'Active' : 'Inactive', grantScope(grant, s.starter, s.desk)].join(' · ')
          : 'None selected'}</dd></div>
      </dl>
      <p>Evidence refers to the starting grants. The verification receipts on the next page use the submitted plan.</p>
    </section>
  )
}

function Verification({ s, report }: { s: KeyShift; report: Grade }) {
  const [misses, filter] = useState(false)
  const failed = report.results.filter(r => r.expected && r.expected !== r.outcome)
  return (
    <section className="card pad km-verification">
      <PrintHeading s={s} title="Verification" />
      <div className="row km-heading">
        <h2>Verification receipts · Batch {s.batch}</h2>
        <label className="no-print">
          <input type="checkbox" checked={misses} onChange={e => filter(e.target.checked)} />
          Missed outcomes only ({failed.length})
        </label>
      </div>
      <p>Compare the workload and labels across batches. IDs and part numbers change. The retry checks a label mismatch and carries no points.</p>
      {misses && !failed.length && <p role="status" className="km-tip no-print">All six required outcomes match. {report.passed ? 'Both evidence checks passed too.' : 'Only the evidence needs review.'}</p>}
      <div className="km-verifications">
        {report.results.map(row => {
          const miss = row.expected && row.expected !== row.outcome
          return (
            <div className={'km-verified' + (misses && !miss ? ' km-filtered' : '')} key={row.id}>
              <div>
                <b>{row.label}</b>
                <small>{row.id} · {row.time} UTC</small>
              </div>
              <div>
                <small>{row.actor} · {row.operation}</small>
                <Labels labels={row.context} />
                {row.duty === 'retry' && <small>Stored copy also requires Part={row.stored.Part}</small>}
              </div>
              <div>
                <Decision value={row.outcome} />
                <small>{row.grants.map(id => s.grants[id]).join(' + ') || 'No matching grant'}</small>
              </div>
              <strong className={miss ? 'bad' : row.expected ? 'good' : ''}>
                {miss ? 'Expected ' + row.expected : row.expected ? 'As required' : 'Unscored'}
              </strong>
              <ReceiptExplanation s={s} id={row.id} />
            </div>
          )
        })}
      </div>
    </section>
  )
}

export function KmsDebrief({ s, go }: { s: KeyShift; go: (page: number) => void }) {
  const [downloaded, showInstructions] = useState('')
  const report = s.report
  if (!report) return (
    <section className="card pad">
      <h1>{s.needsReview || s.history.length ? 'Recheck needed' : 'No grade yet'}</h1>
      <p>Open Grants and run Check grants to test your draft on a new set of backups.</p>
    </section>
  )
  const previous = s.history.at(-2)
  const delta = report.score - (previous?.score ?? 0)
  const firstMiss = report.checks.findIndex(c => !c.passed)
  const missed = new Map(report.results
    .filter(row => row.expected && row.expected !== row.outcome)
    .map(row => [row.label, row.id]))
  const working = report.results.filter(row => row.expected && row.expected === row.outcome).length
  const evidence = report.checks.slice(0, 2).filter(check => check.passed).length
  const title = report.passed ? 'Backup access verified' : working === 6 ? 'Review your evidence'
    : evidence < 2 ? 'Review evidence and grants' : 'Review the grant plan'
  const filename = 'kms-001-local-report-a' + s.attempt + '-g' + s.batch + '-score' + report.score + '.json'
  const cited = s.baseline.find(row => row.id === s.draft.event)
  return (
    <>
      <PrintHeading s={s} title="Score" />
      <section className="ta-score km-score">
        <div>
          <span className="eyebrow">KMS-001 · Local verification · <span>Batch {s.batch}</span></span>
          <h1>{title}</h1>
          <p>{report.checked.slice(0, 19).replace('T', ' ')} UTC</p>
          <div className="km-totals">
            <span>{working} of 6 required outcomes match</span>{' '}
            <span>{evidence} of 2 evidence checks passed</span>
          </div>
          {working === 6 && !report.passed && (
            <p className="no-print">Keep this plan. Revisit {evidence === 0 ? 'the receipt and its grant' :
              report.checks[0].passed ? 'the original grant' : 'the first unexpected read'}, then check again.</p>
          )}
          <div className="group no-print">
            <button className="secondary" onClick={() => {
              downloadJson(snapshot(s), filename)
              showInstructions(filename)
            }}><Download />Download report</button>
            <button className="secondary" onClick={() => window.print()}><Printer />Print report</button>
          </div>
        </div>
        <div>
          <strong>{report.score} / 100</strong>
          {previous && <small>{delta > 0 ? '+' : ''}{delta} since {s.partialHistory ? 'last available check' : 'last check'}</small>}
          <GradeReview report={report} />
        </div>
      </section>
      {downloaded === filename && (
        <div className="km-continue no-print" role="status">
          <KmsFileHelp kind="report" filename={filename} />
        </div>
      )}
      <CheckChanges scenario="kms-001" state={s} previous={previous} partial={s.partialHistory} />
      {report.passed && <KmsEffects key={'effects-' + s.revision} s={s} report={report} />}
      {report.passed && <KmsHandoff key={s.revision} report={report} />}
      <section className="card pad km-checks">
        <div className="row km-heading">
          <h2>Verification checks</h2>
          {firstMiss >= 0 && <button className="link no-print" onClick={() => go(firstMiss < 2 ? 1 : 2)}>
            {firstMiss < 2 ? 'Revisit original receipts' : 'Revise grant plan'}
          </button>}
        </div>
        {s.citationNote && (
          <p className="km-tip km-citation no-print"><b>Your original pair.</b> {s.citationNote}</p>
        )}
        {report.checks.map((check, i) => (
          <div className="ta-check" key={check.name} {...reviewItem(check, 'grant-detail-' + i)}>
            {check.passed ? <CircleCheck aria-label="Passed" /> : <CircleX className="ta-miss" aria-label="Failed" />}
            <div>
              <b>{check.name}</b>
              <small id={'grant-detail-' + i}>{check.detail}</small>
              {missed.has(check.name) && (
                <button className="link no-print" onClick={() => explain(missed.get(check.name)!)}>
                  See receipt {missed.get(check.name)}
                </button>
              )}
            </div>
            <b>
              {check.points}/{check.max}
              {previous && previous.points[i] !== check.points && (
                <small>{check.points > previous.points[i] ? 'Gained' : 'Lost'} {check.max}</small>
              )}
            </b>
          </div>
        ))}
      </section>
      <PrintFinding s={s} />
      <Verification key={s.revision} s={s} report={report} />
      <section className="card pad km-summary">
        <h2>Backup handoff · {s.desk}</h2>
        <p><code>{s.alias}</code> · Attempt {s.attempt} · Revision {s.revision}</p>
        <p className="no-print">Selected receipt · {cited ? [cited.id, cited.actor, cited.operation, cited.outcome].join(' · ') : 'None'}<br />
          Selected grant · {s.draft.grant ? s.grants[s.draft.grant] : 'None'}</p>
        <dl className="km-roles">
          {grantIds.map(id => (
            <div key={id}><dt>{s.grants[id]}</dt><dd>{s.draft[id] ? grantScope(id, s.draft, s.desk) : 'Inactive'}</dd></div>
          ))}
        </dl>
        <KmsHistory key={s.revision} shift={s} report={report} />
        <p>These checks model future access to fictional backups. They cannot undo earlier reads or verify a real key.</p>
        <VerifyReport snapshot={snapshot(s)} />
      </section>
    </>
  )
}
