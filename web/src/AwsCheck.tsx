import { useRef } from 'react'
import { Cloud, Check, X } from 'lucide-react'
import type { CaseFile, LiveCheck } from './model'
import { running } from './model'

export type AwsProps = { awsRegion: string | null; deploy: () => void; awsError: string }

const steps = {
  checking: 'Checking the training account',
  deploying: 'Creating temporary roles, functions and storage',
  testing: 'Comparing both policies with live S3 requests',
  cleaning: 'Removing test data and verifying stack deletion',
  attention: 'Cleanup needs attention',
  error: 'Verification incomplete',
  complete: 'Verification complete',
}

export function AwsCheck({
  live,
  file,
  awsRegion,
  deploy,
  awsError,
}: AwsProps & { live: LiveCheck | null; file: CaseFile }) {
  const dialog = useRef<HTMLDialogElement>(null)
  if (!awsRegion && !live)
    return (
      <details className="card pad preview no-print">
        <summary>Optional AWS verification</summary>
        <p className="muted">
          You are grading locally. To check your saved revision against real S3 requests, restart this
          workspace with a training profile and region. Temporary resources may incur charges.
        </p>
        <pre>python lab.py web --aws-profile cdl-iam001 --region ap-northeast-2</pre>
      </details>
    )
  const canRun = awsRegion && (!live || live.phase === 'error')
  const result = live?.phase === 'complete' ? live.result : null
  const success = !!result?.passed
  return (
    <section className="card pad awscheck">
      <div className="row">
        <h2>
          <Cloud />
          AWS verification
        </h2>
        <code>{live?.region || awsRegion}</code>
      </div>
      {live && (
        <>
          <p role="status" className={result ? (success ? 'good' : 'bad') : ''}>
            <b>{result ? (success ? 'Resolved on AWS' : 'Review required') : steps[live.phase]}</b>
            {result &&
              ' · ' +
                result.met +
                ' of 6 duties met · ' +
                result.matched +
                ' of ' +
                result.total +
                ' local predictions matched AWS'}
          </p>
          <small>
            {live.stack} · {live.updated} UTC
          </small>
          {running(live) && (
            <>
              <progress aria-label="AWS verification in progress" />
              <small>Keep the server running. This view updates automatically.</small>
            </>
          )}
          {live.message && <p className="bad">{live.message}</p>}
          {live.phase === 'attention' && (
            <p>
              Inspect CloudFormation in the region above. Resume only after confirming cleanup in the
              terminal.
            </p>
          )}
          {result && (
            <>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Role and duty</th>
                      <th>Original</th>
                      <th>Draft on AWS</th>
                      <th>Required</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.checks.map((row) => (
                      <tr key={row.role + row.duty}>
                        <td>
                          {file.roles[row.role]} · {file.operations[row.duty].label}
                          <small>
                            {row.operation} · {row.key}
                          </small>
                        </td>
                        <td>{row.before}</td>
                        <td>
                          <b className={row.passed && row.match ? 'good' : 'bad'}>{row.aws}</b>
                          <small>
                            {row.response}
                            {!row.match && ' · Local prediction ' + row.local}
                          </small>
                        </td>
                        <td>{row.required}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted">
                The auditor checked the object contents after each desk ran. The local score also covers
                diagnosis, policy hygiene and prevention.
              </p>
            </>
          )}
          {live.cleanup?.stack === 'DELETE_COMPLETE' && (
            <div className="aws-clean good">
              <Check />
              Stack deleted · {live.cleanup.deleted.length} resources removed
            </div>
          )}
        </>
      )}
      {awsError && (
        <p role="alert" className="bad">
          {awsError}
        </p>
      )}
      {canRun && (
        <>
          <p className="muted">
            Compare this saved revision with the original policy using real S3 requests in a temporary stack.
            AWS charges may apply.
          </p>
          <button className="secondary no-print" onClick={() => dialog.current?.showModal()}>
            <Cloud />
            Verify on AWS
          </button>
          <dialog ref={dialog} aria-labelledby="deploy-title">
            <div className="row">
              <h2 id="deploy-title">Deploy this revision?</h2>
              <button aria-label="Close confirmation" onClick={() => dialog.current?.close()}>
                <X />
              </button>
            </div>
            <p>
              This creates a private bucket, three IAM roles and three Lambda functions in <b>{awsRegion}</b>{' '}
              using the server's AWS profile. Requests use synthetic data. AWS charges may apply.
            </p>
            <p>
              Keep the terminal running until deletion is confirmed. Editing is paused during verification.
            </p>
            <div className="group">
              <button className="secondary" onClick={() => dialog.current?.close()}>
                Cancel
              </button>
              <button
                className="primary"
                onClick={() => {
                  dialog.current?.close()
                  deploy()
                }}
              >
                Deploy and verify
              </button>
            </div>
          </dialog>
        </>
      )}
    </section>
  )
}
