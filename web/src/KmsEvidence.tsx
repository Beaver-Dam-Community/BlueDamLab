import { Download, Printer } from 'lucide-react'
import { downloadJson } from './downloadJson'
import { KmsFileHelp } from './KmsFileHelp'
import type { KeyShift } from './kmsModel'

export function KmsEvidence({ s }: { s: KeyShift }) {
  const file = s.caseFile
  const filename = 'kms-001-local-evidence-' + s.desk.toLowerCase() + '-a' + s.attempt + '.json'
  return (
    <>
      <div className="km-files row no-print">
        <div>
          <b>Original case file</b>
          <small>Seven receipts and the starting grants. No answers or grades.</small>
          <details className="km-replay">
            <summary>Start this case again from a file</summary>
            <KmsFileHelp kind="evidence" filename={filename} />
          </details>
        </div>
        <div className="group">
          <button className="secondary" onClick={() => downloadJson(file, filename)}><Download />Download evidence</button>
          <button className="secondary" onClick={() => window.print()}><Printer />Print evidence</button>
        </div>
      </div>
      <section className="km-case-paper paper-only" aria-label="Original case file">
        <div className="paper-id">BlueDamLab · KMS-001 · Original evidence</div>
        <h1>The Backup Key</h1>
        <p>{file.request}</p>
        <p><code>{file.alias}</code> · Fictional activity · All times UTC</p>
        <h2>Original receipts</h2>
        <table>
          <thead>
            <tr><th>Receipt</th><th>Job</th><th>Requested labels</th><th>Result</th></tr>
          </thead>
          <tbody>
            {file.receipts.map(r => (
              <tr key={r.id}>
                <th scope="row">{r.id}<br />{r.time}</th>
                <td>{r.actor}<br />{r.operation}</td>
                <td>
                  {Object.entries(r.context).map(([key, value]) => <code key={key}>{key}={value} </code>)}
                  {r.stored.Part && !r.context.Part && <div>Stored copy also has Part={r.stored.Part}</div>}
                </td>
                <td>{r.outcome}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <h2>Original grants</h2>
        <table>
          <thead><tr><th>Grant</th><th>State</th><th>Job, operation and label requirements</th></tr></thead>
          <tbody>
            {file.originalGrants.map(g => (
              <tr key={g.name}>
                <th scope="row">{g.name}</th>
                <td>{g.active ? 'Active' : 'Inactive'}</td>
                <td>{g.scope}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>One active grant can authorize a job. Includes permits extra labels. Exactly requires the listed pairs alone.
          Opening a copy also requires every original label.</p>
        <h2>Record your finding</h2>
        <p className="km-line">Which unexpected read succeeded first? Which grant allowed it?</p>
        <p className="km-line">Which request failed despite a matching grant? What was missing?</p>
        <p className="km-line">How will you protect the manifest while restoring a new part?</p>
      </section>
    </>
  )
}
