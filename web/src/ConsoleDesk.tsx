import { useState, useEffect } from 'react'
import { ExternalLink, Copy, RefreshCw } from 'lucide-react'
import { request } from './model'
import type { CaseFile, Environment } from './model'
import { useDesk } from './Workbench'

type Lookup = { account: string; assignments: Record<string, string[]>; checked: string }
export type ConsoleVisit = {
  status?: string
  verified?: string
  confirmed?: string
  lookup?: Lookup
}
export function utc(value?: string) {
  if (!value) return ''
  const d = new Date(value)
  return Number.isNaN(d.valueOf()) ? value : d.toISOString().slice(0, 19).replace('T', ' ') + ' UTC'
}
export function Runtime({ env }: { env: Environment }) {
  const [clock, tick] = useState(Date.now())
  useEffect(() => {
    const id = setInterval(() => tick(Date.now()), 15000)
    return () => clearInterval(id)
  }, [])
  const elapsed = env.started
    ? Math.max(0, Math.floor(((env.ended ? Date.parse(env.ended) : clock) - Date.parse(env.started)) / 60000))
    : undefined
  return (
    <small className="runtime">
      {elapsed !== undefined && <>AWS runtime · {elapsed} min · </>}
      {env.phase === 'deleted'
        ? 'Resources removed'
        : env.expires
          ? 'Cleanup due ' + utc(new Date(env.expires * 1000).toISOString())
          : 'Automatic cleanup off'}
    </small>
  )
}
function CopyName({ value, label }: { value: string; label: string }) {
  const [text, set] = useState('Copy')
  return (
    <button
      className="link copy-name"
      aria-label={'Copy ' + label}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value)
          set('Copied')
        } catch {
          set('Select the name to copy')
        }
      }}
    >
      <Copy size={14} />
      {text}
    </button>
  )
}
export function ConsoleDesk({ env, file }: { env: Environment; file: CaseFile }) {
  const { session, updateSession } = useDesk()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const lookup = session.lookup
  async function refresh() {
    setBusy(true)
    setError('')
    try {
      const data = await request<Lookup>('desk', { stack: env.stack })
      if (!/^\d{12}$/.test(data.account) || !data.account.endsWith(env.accountSuffix || ''))
        throw new Error('Check your training account.')
      updateSession({ lookup: data })
    } catch (e) {
      updateSession({ lookup: undefined, confirmed: undefined, verified: undefined, status: '' })
      setError(e instanceof Error ? e.message : 'Could not read the stack.')
    } finally {
      setBusy(false)
    }
  }
  const policies = Object.entries(env.policies || {})
  return (
    <section className="console-desk">
      <h3>Work in the AWS console</h3>
      <p>
        Load this stack’s policy links and role assignments. This read uses the server profile and leaves your
        score unchanged.
      </p>
      <div className="group">
        <button className="secondary" onClick={refresh} disabled={busy}>
          <RefreshCw size={16} />
          {busy ? 'Reading IAM…' : lookup ? 'Refresh assignments' : 'Load IAM links'}
        </button>
        {lookup && <small>Last read · {utc(lookup.checked)}</small>}
      </div>
      {error && (
        <p role="alert" className="bad">
          {error} Assignments unavailable. Retry before editing.
        </p>
      )}
      <h3>1. Confirm the browser role</h3>
      <p>
        Already using <b>CDL-IAM001-Operator</b>? Select that session for each policy link. Otherwise use
        Switch role, select your training IAM user (normally <b>CDL-IAM001-Login</b>) as the source, then
        verify the operator name in the top right of AWS.
      </p>
      {lookup && (
        <a
          className="secondary"
          href={
            'https://signin.aws.amazon.com/switchrole?account=' +
            lookup.account +
            '&roleName=CDL-IAM001-Operator'
          }
          target="_blank"
          rel="noopener noreferrer"
        >
          Switch role <ExternalLink size={15} />
        </a>
      )}
      <details>
        <summary>Multiple sessions or access denied?</summary>
        <p>
          In the AWS account menu, open the arrow beside Add session and choose Switch role. Use the training
          account ID and role name above. If you see iam:GetRole denied, check which session opened the link.
        </p>
        <p>
          If the role page shows zero policies with iam:ListPolicies denied, use the policy links below. The
          role page could not load the list. A ListPolicyGenerations warning concerns the policy generation
          panel.
        </p>
      </details>
      <label className="radio">
        <input
          type="checkbox"
          checked={!!session.confirmed}
          onChange={(e) =>
            updateSession({ confirmed: e.target.checked ? new Date().toISOString() : undefined })
          }
        />
        I checked my training role in the AWS console.
      </label>
      <h3>2. Open a managed policy</h3>
      <p>
        For grants, choose <b>Edit permissions → JSON → Next</b>. Review the objects and save as the default
        version. For assignments, open <b>Entities attached → Attached as a permissions policy</b>. Match the
        exact desk role below and choose <b>Detach</b>. Keep permissions boundaries and trust unchanged.
      </p>
      {!lookup && (
        <small>Use Load IAM links above to see current attachments and open policies directly.</small>
      )}
      <details>
        <summary>Before saving a change</summary>
        <p>
          Check the policy name and every attached desk. Use the object ARNs from this lab. If the editor
          reports a validation problem, review the JSON and effective permissions before saving. Confirm the
          success message in AWS. Only a fresh grade tests the result.
        </p>
      </details>
      {policies.map(([name, physical]) => {
        const assigned = lookup
          ? Object.entries(lookup.assignments)
              .filter(([, names]) => names.includes(name))
              .map(([role]) => file.roles[role])
          : []
        return (
          <div key={physical} className="iam-policy">
            <div className="row">
              {lookup ? (
                <a
                  className="link"
                  href={
                    'https://console.aws.amazon.com/iam/home#/policies/details/' +
                    encodeURIComponent('arn:aws:iam::' + lookup.account + ':policy/' + physical)
                  }
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {name} <ExternalLink size={15} />
                </a>
              ) : (
                <b>{name}</b>
              )}
              <CopyName value={physical} label={name} />
            </div>
            <code>{physical}</code>
            {lookup && <small>Attached to · {assigned.join(' · ') || 'No desk roles'}</small>}
          </div>
        )
      })}
      <details className="desk-names">
        <summary>Match the exact role names in Entities attached</summary>
        {Object.entries(env.roles || {}).map(([role, name]) => (
          <div key={role}>
            <div className="row">
              <a
                className="link"
                href={'https://console.aws.amazon.com/iam/home#/roles/details/' + encodeURIComponent(name)}
                target="_blank"
                rel="noopener noreferrer"
              >
                {file.roles[role]} <ExternalLink size={15} />
              </a>
              <CopyName value={name} label={file.roles[role]} />
            </div>
            <code>{name}</code>
          </div>
        ))}
      </details>
      {lookup && (
        <small>Last read · {utc(lookup.checked)}. Use Refresh assignments after changing attachments.</small>
      )}
    </section>
  )
}
