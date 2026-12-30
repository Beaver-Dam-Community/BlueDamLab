import { useRef, useState } from 'react'
import { useDesk } from './Workbench'
import { ConsoleDesk, Runtime, utc } from './ConsoleDesk'
import { Cloud, Trash2, X } from 'lucide-react'
import { request } from './model'
import type { CaseFile, ConsoleAction, Environment } from './model'

const labels = {
  idle: 'Start your AWS lab',
  creating: 'Creating the exercise stack',
  grading: 'Checking IAM and testing S3 access',
  ready: 'Console lab active',
  deleting: 'Removing exercise resources',
  deleted: 'Stack deleted',
  attention: 'Check the stack',
}

export function ConsolePanel({
  env,
  region,
  file,
  run,
  error,
}: {
  env: Environment
  region: string
  file: CaseFile
  run: (action: ConsoleAction, minutes?: number) => void
  error: string
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [ending, setEnding] = useState(false)
  const [timer, setTimer] = useState<number | null>(null)
  const [minutes, setMinutes] = useState(30)
  const { session, updateSession } = useDesk()
  const [checking, setChecking] = useState(false)
  const restoring = env.phase === 'deleted'
  const status = checking ? 'Checking identity…' : session.status
  const identityOK = !!session.verified && !checking
  async function check() {
    setChecking(true)
    try {
      const identity = await request<{
        identity: string
        accountSuffix: string
        region: string
        checked: string
      }>('preflight', {})
      if ((env.accountSuffix && identity.accountSuffix !== env.accountSuffix) || identity.region !== region)
        throw new Error('Training account or region changed.')
      updateSession({
        verified: identity.checked || new Date().toISOString(),
        status:
          identity.identity +
          ' · Account …' +
          identity.accountSuffix +
          ' · ' +
          identity.region +
          ' · Identity verified',
      })
    } catch (e) {
      updateSession({
        verified: undefined,
        confirmed: undefined,
        lookup: undefined,
        status: e instanceof Error ? e.message : 'Identity check failed',
      })
    } finally {
      setChecking(false)
    }
  }
  function confirm(remove: boolean) {
    setTimer(null)
    setEnding(remove)
    dialog.current?.showModal()
  }
  const working = ['creating', 'grading', 'deleting'].includes(env.phase)
  return (
    <section className="card pad console-panel">
      <div className="row">
        <h2 role="status">
          <Cloud />
          {labels[env.phase]}
        </h2>
        <code>
          {env.region || region}
          {env.accountSuffix ? ' · Account …' + env.accountSuffix : ''}
        </code>
      </div>
      {env.stack && <small>{env.stack}</small>}
      {env.started && <Runtime env={env} />}
      {!working && (
        <div className="lab-tools">
          <button className="link" disabled={status === 'Checking identity…'} onClick={check}>
            Check CLI login
          </button>
          <small aria-live="polite" className={identityOK ? 'good' : ''}>
            {status || 'Check the server profile separately from your AWS browser session.'}
          </small>
          <dl className="aws-readiness">
            <div>
              <dt>Server CLI</dt>
              <dd>
                {identityOK
                  ? 'Verified on request · ' + utc(session.verified)
                  : status === 'Checking identity…'
                    ? 'Checking'
                    : status
                      ? 'Check failed'
                      : 'Not checked'}
              </dd>
            </div>
            <div>
              <dt>Lab deployment</dt>
              <dd>{env.phase === 'ready' ? 'Active' : labels[env.phase]}</dd>
            </div>
            <div>
              <dt>AWS grading</dt>
              <dd>
                {env.checked ? utc(env.checked) : env.phase === 'ready' ? 'Ready to run' : 'Unavailable'}
              </dd>
            </div>
            <div>
              <dt>Browser role</dt>
              <dd>
                {session.confirmed ? 'Self-confirmed · ' + utc(session.confirmed) : 'Manual check required'}
              </dd>
            </div>
          </dl>
          <small>
            CLI identity checks cannot see your browser session. Sign in to the same account in the AWS
            console.
          </small>
          <small>Checks record a point in time. Recheck after switching sessions or signing in again.</small>
          <details>
            <summary>Estimated AWS usage and cost</summary>
            <p>
              Example budget for ten short checks · under US$0.01 in request and compute charges assuming 500
              S3 requests at $0.01 per 1,000 and 100 Lambda calls at 128 MB for one second each at $0.00002
              per GB-second plus $0.20 per million calls.
            </p>
            <p>
              Illustrative rates only. Region, storage, logs, taxes, retries and other account services can
              change your bill. No spending cap is enforced.
            </p>
            <div className="references">
              <a href="https://aws.amazon.com/s3/pricing/" target="_blank" rel="noreferrer">
                S3 rates ↗
              </a>
              <a href="https://aws.amazon.com/lambda/pricing/" target="_blank" rel="noreferrer">
                Lambda rates ↗
              </a>
            </div>
          </details>
        </div>
      )}
      {env.phase === 'creating' && (
        <ol className="stages">
          {[
            'Identity check',
            'Provisioning IAM, S3 and Lambda',
            'Verifying stack and resource inventory',
          ].map((s, i) => (
            <li key={s} aria-current={env.stage === s ? 'step' : undefined}>
              {i + 1}. {s}
            </li>
          ))}
        </ol>
      )}
      {working && (
        <>
          <progress aria-label="AWS request in progress" />
          <p>Keep the terminal running. This page updates automatically.</p>
          {env.phase === 'grading' && (
            <p>
              Reading both roles, checking six S3 decisions and re-reading the policy versions. Keep your
              policies unchanged until verification finishes.
            </p>
          )}
        </>
      )}
      {(env.message || error) && (
        <p className="bad" role="alert">
          {error || env.message}
        </p>
      )}
      {env.phase === 'idle' && (
        <>
          <p>
            Practice in the AWS console with two real IAM roles and three customer managed policies. The
            grader reads your saved changes and tests six S3 operations on synthetic files.
          </p>
          <p>
            Use a dedicated training account. Charges may apply. The stack stays active until you end the lab.
          </p>
          <button className="primary" onClick={() => confirm(false)}>
            Start console lab
          </button>
        </>
      )}
      {env.phase === 'ready' && (
        <>
          <ConsoleDesk env={env} file={file} />
          <details>
            <summary>Object ARNs and allowed policy format</summary>
            <p>
              Use the JSON editor with version 2012-10-17 and exact Allow statements for these pairs. Save
              edits as the default policy version.
            </p>
            {Object.values(file.operations).map((op) => (
              <p key={op.key}>
                <b>
                  {op.label} · s3:{op.action}
                </b>
                <br />
                <code>
                  arn:aws:s3:::{env.bucket}/case-0/{op.key}
                </code>
              </p>
            ))}
          </details>
          <h3>3. Test your changes</h3>
          <p>
            Choose a safeguard under Next handover. Select <b>Check AWS environment</b> after saving each
            change. IAM changes can take time to appear.
          </p>
        </>
      )}
      {env.phase === 'deleted' && (
        <div>
          {env.cleanup?.stack === 'DELETE_COMPLETE' ? (
            <>
              <p className="good">
                Deletion verified · {env.cleanup.deleted.length} resources removed.{' '}
                {env.cleanup.buckets_emptied ? 'Bucket emptied.' : ''}
              </p>
              <p>
                Restore the same incident with its original IAM settings and keep your findings. Restart lab
                generates a new shift.
              </p>
              <button className="secondary" onClick={() => confirm(false)}>
                Restore same lab
              </button>
            </>
          ) : (
            <p>No automatic deletion receipt. Review CloudFormation before restarting.</p>
          )}
        </div>
      )}
      {env.phase === 'ready' && (
        <div className="lab-tools" id="lab-cleanup">
          <b>Automatic cleanup</b>
          <small>
            {env.expires
              ? 'Scheduled for ' + utc(new Date(env.expires * 1000).toISOString())
              : 'Off · Resources remain active until you end the lab.'}
          </small>
          <small>
            Keep this server running with a valid AWS login. A missed deadline is retried when this workspace
            reopens. Check the deletion receipt.
          </small>
          <div className="group">
            <select
              aria-label="Cleanup interval"
              value={minutes}
              onChange={(e) => setMinutes(Number(e.target.value))}
            >
              {[30, 60, 120].map((m) => (
                <option key={m} value={m}>
                  {m} min
                </option>
              ))}
            </select>
            <button
              className="secondary"
              onClick={() => {
                setTimer(minutes)
                dialog.current?.showModal()
              }}
            >
              Schedule cleanup
            </button>
            {env.expires && (
              <button className="link" onClick={() => run('timer', 0)}>
                Cancel cleanup
              </button>
            )}
          </div>
          <p>To reset IAM, end the lab and choose Restore same lab after deletion is verified.</p>
        </div>
      )}
      {['ready', 'attention'].includes(env.phase) && (
        <div className="row actions">
          <small>
            {env.expires
              ? 'Keep the local server running for cleanup.'
              : 'Closing this page leaves resources running.'}
          </small>
          <button className="secondary" onClick={() => confirm(true)}>
            <Trash2 />
            End lab
          </button>
        </div>
      )}
      <dialog ref={dialog} aria-labelledby="console-title">
        <div className="row">
          <h2 id="console-title">
            {timer
              ? 'Schedule automatic deletion?'
              : ending
                ? 'End this lab?'
                : restoring
                  ? 'Restore this incident?'
                  : 'Deploy console lab?'}
          </h2>
          <button aria-label="Close dialog" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </div>
        {timer ? (
          <p>
            Delete this exercise stack and synthetic objects in {timer} minutes. Saved grades remain. The
            server must be running and signed in. If offline, deletion resumes when reopened.
          </p>
        ) : ending ? (
          <p>
            Remove this stack and its synthetic records from {env.region}. Saved grades remain in your
            workspace. This cannot be undone.
          </p>
        ) : (
          <p>
            Create a private bucket, three IAM roles, three editable policies and three functions in {region}.
            AWS charges may apply. End the lab here when finished.
          </p>
        )}
        <div className="group">
          <button className="secondary" onClick={() => dialog.current?.close()}>
            Cancel
          </button>
          <button
            className="primary"
            onClick={() => {
              dialog.current?.close()
              timer ? run('timer', timer) : run(ending ? 'delete' : restoring ? 'restore' : 'create')
            }}
          >
            {timer ? 'Confirm schedule' : ending ? 'Delete lab resources' : 'Deploy lab'}
          </button>
        </div>
      </dialog>
    </section>
  )
}
