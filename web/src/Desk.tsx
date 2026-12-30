import { useDesk } from './Workbench'
import { Files, ArrowRight, Activity, CheckCircle2, CircleAlert } from 'lucide-react'
import type { CaseFile, Attempt } from './model'

export function Desk({ file, open }: { file: CaseFile; open: (id: string) => void }) {
  const { visit, patch } = useDesk()
  const page = visit.search.desk
  const set = (desk: string) => patch({ search: { ...visit.search, desk } })
  const { desk, handover: h } = file
  const jump = (ref: string) => (
    <button className="link" onClick={() => open(ref)}>
      {ref}
      <ArrowRight />
    </button>
  )
  return (
    <section className="card pad dossier">
      <div className="row">
        <h2>
          <Files />
          Case records
        </h2>
        <div className="segments">
          {['Change ticket', 'Policy history', 'Object versions'].map((k) => (
            <button key={k} aria-pressed={page === k} onClick={() => set(k)}>
              {k}
            </button>
          ))}
        </div>
      </div>
      {page === 'Change ticket' ? (
        <>
          <div className="receipt">
            <div>
              <code>{h.id}</code>
              <h3>{desk.reason}</h3>
              <small>
                {desk.requestedBy} · Approved by {desk.approver}
              </small>
            </div>
            <div>
              <b>Closed</b>
              <small>{h.window}</small>
            </div>
          </div>
          <p>
            {desk.scope} {desk.exit}
          </p>
          <small>{h.note}</small>
          <details className="standards">
            <summary>Review acceptance criteria</summary>
            <p>
              Match all six entries in the duty roster. Each managed policy must respect separation of write
              duties, including policies with no assignments. Document the request and supporting changes.
            </p>
          </details>
        </>
      ) : page === 'Policy history' ? (
        <>
          <p className="muted">Change receipts · Select a reference to inspect the management event.</p>
          {desk.receipts.map((r) => (
            <div className="ledger" key={r.ref}>
              <code>{r.time}</code>
              <div>
                <b>{r.policy}</b>
                <small>
                  {r.target} {r.note}
                </small>
              </div>
              {jump(r.ref)}
            </div>
          ))}
        </>
      ) : (
        <>
          <p className="muted">Shift version index · Successful object saves, in UTC. Contents withheld.</p>
          {desk.versions.map((r) => (
            <div className="ledger" key={r.ref}>
              <code>{r.time}</code>
              <div>
                <b>{r.key}</b> <code>{r.version}</code>
              </div>
              {jump(r.ref)}
            </div>
          ))}
        </>
      )}
    </section>
  )
}

export function ServiceReview({
  file,
  state,
  inspect,
}: {
  file: CaseFile
  state: Attempt
  inspect: (id: string) => void
}) {
  const report = state.report!
  const previous = state.previous
  const delta = report.score - (previous?.score ?? report.score)
  const labels: Record<string, string> = {
    'view-status': 'Status monitoring',
    'publish-release': 'Release publishing',
    'update-access': 'Access registration',
  }
  if (report.checks.length !== 6) return null
  const failed = report.checks.filter((c) => !c.passed)
  return (
    <section className="card pad services">
      <div className="row">
        <h2>
          <Activity />
          Business continuity
        </h2>
        {previous && (
          <span className="release-tag">
            Previous {previous.score} · {delta > 0 ? '+' : ''}
            {delta} points
          </span>
        )}
      </div>
      <div className="service-grid">
        {[...Object.keys(labels), 'separation'].map((key) => {
          const separation = key === 'separation'
          const rows = report.checks.filter((c) =>
            separation ? c.required === 'deny' : c.duty === key && c.required === 'allow',
          )
          const ok = rows.every((c) => c.passed)
          return (
            <div key={key}>
              <small>{labels[key] || 'Duty separation'}</small>
              <b className={ok ? 'good' : 'bad'}>
                {ok ? <CheckCircle2 /> : <CircleAlert />}
                {separation ? (ok ? 'Enforced' : 'Exposure') : ok ? 'Operational' : 'Disrupted'}
              </b>
            </div>
          )
        })}
      </div>
      {failed.map((c) => (
        <div className="finding" key={c.role + c.duty}>
          <b>
            {file.roles[c.role]} · {file.operations[c.duty].label}
          </b>
          <p>
            {c.required === 'allow'
              ? 'A required operation is unavailable. Compare the last working grant with the current assignments.'
              : c.after.length > 1
                ? 'Multiple grants still permit this operation. Review every path to this object.'
                : 'An out-of-scope write is still possible. Check the effective permissions for this object.'}
          </p>
          <div className="decision-jump">
            <small>
              Required · {c.required} · {c.s3 ? 'S3 · ' + c.s3.response : 'Observed · ' + c.observed}
            </small>
            <button className="link" onClick={() => inspect(c.role + '-' + c.duty)}>
              Inspect decision <ArrowRight size={14} />
            </button>
          </div>
          <small>
            {c.events.length
              ? 'Post-handover evidence · ' + c.events.join(', ')
              : 'No matching request after handback. Verified independently.'}
          </small>
        </div>
      ))}
      {previous && (
        <div className="comparison">
          <b>Since the previous check</b>
          {report.checks.map((c) => {
            const old = previous.checks.find((x) => x.duty === c.duty && x.role === c.role)
            if (
              !old ||
              (old.observed === c.observed && [...old.after].sort().join() === [...c.after].sort().join())
            )
              return null
            return (
              <small key={c.role + c.duty}>
                {file.roles[c.role]} · {file.operations[c.duty].label} · {old.observed} → {c.observed} ·{' '}
                {old.after.length} → {c.after.length} grants
              </small>
            )
          })}
          <small className="no-changes">Effective access and grant sources are unchanged.</small>
        </div>
      )}
      <div className="references">
        <a
          href="https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html"
          target="_blank"
          rel="noreferrer"
        >
          How IAM evaluates access ↗
        </a>
        <a
          href="https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_managed-versioning.html"
          target="_blank"
          rel="noreferrer"
        >
          Policy versions ↗
        </a>
      </div>
    </section>
  )
}
