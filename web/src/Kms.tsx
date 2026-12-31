import { useRef, useState, type KeyboardEvent } from 'react'
import { Archive, ArrowRight, DatabaseBackup, FileKey2, KeyRound, LockKeyhole, PackageCheck } from 'lucide-react'
import { BatchLab, type SaveStatus } from './BatchLab'
import { downloadPlan, grantIds, grantScope, type EditProps, type KeyShift } from './kmsModel'
import { Labels, Decision } from './KmsReceipt'
import { KmsEvidence } from './KmsEvidence'
import { KmsFileHelp } from './KmsFileHelp'
import { sameJson } from './model'
import { isKmsDraft } from './visitStorage'
import { restartNotice } from './RestartChoice'
import { KmsGuide } from './KmsGuide'
import { KmsDebrief } from './KmsDebrief'
import './kms.css'

function jumpTo(heading: HTMLHeadingElement | null) {
  heading?.focus({ preventScroll: true })
  heading?.scrollIntoView({ block: 'start' })
}

// Some engines move the radio selection before scrolling the label into
// view. Let the native arrow action finish, then reveal only a clipped row.
function revealChoice(event: KeyboardEvent<HTMLFieldSetElement>) {
  if (!event.key.startsWith('Arrow')) return
  const group = event.currentTarget
  requestAnimationFrame(() => {
    const input = document.activeElement
    if (!(input instanceof HTMLInputElement) || input.type !== 'radio' || !group.contains(input)) return
    const label = input.closest('label')
    if (!label) return
    const { left, width, top, bottom } = label.getBoundingClientRect()
    const visible = (y: number) => label.contains(document.elementFromPoint(left + width / 2, y))
    if (!visible(top + 1) || !visible(bottom - 1)) label.scrollIntoView({ block: 'center' })
  })
}

function Briefing({ s, status, go }: { s: KeyShift; status: SaveStatus; go: (step: number) => void }) {
  // A new browser or port still has the server's work, but no remembered step.
  const resume = s.report ? 3 : s.draft.event && s.draft.grant ? 2 : 1
  return (
    <>
      <div className="km-intro">
        <div className="kicker"><span className="level">Easy</span> AWS KMS · Local simulation</div>
        <h1>The Backup Key</h1>
        <p>An unexpected read succeeded during the {s.desk} trial. Your next restore starts in an hour.</p>
        {status === 'saved' && !s.needsReview && s.revision > 0 && (
          <button className="secondary no-print" onClick={() => go(resume)}>
            {s.report ? 'Open last check' : 'Resume draft'} <ArrowRight />
          </button>
        )}
      </div>
      <div className="km-columns">
        <section className="card pad km-order">
          <h2><DatabaseBackup /> Request from the recovery lead</h2>
          <p>Keep the next backup and restore running.</p>
          <div className="km-alias"><KeyRound /><code>{s.alias}</code></div>
          <dl className="km-roles">
            <div><dt>Restore</dt><dd>Open only {s.desk} full and incremental backups. Exclude other desks and the file list (manifest).</dd></div>
            <div><dt>Writer</dt><dd>Keep sealing new backups with Encrypt.</dd></div>
            <div><dt>Exporter</dt><dd>Stop this retired job from opening backups.</dd></div>
          </dl>
        </section>
        <section className="card pad">
          <h2><FileKey2 /> Two copies to keep working</h2>
          <p>A backup carries labels called its <b>encryption context</b>. A part has one extra label.</p>
          <div className="km-samples">
            {(['full', 'part'] as const).map(duty => {
              const row = s.baseline.find(r => r.duty === duty)!
              return (
                <div key={duty}>
                  {duty === 'full' ? <Archive /> : <PackageCheck />}
                  <div><b>{duty === 'full' ? 'Full backup' : 'Incremental backup'}</b><Labels labels={row.stored} /></div>
                </div>
              )
            })}
          </div>
          <p>The next part will carry a different number.</p>
          <details className="km-basics">
            <summary>What is a KMS grant?</summary>
            <p>A grant lets a named job use a key for an operation. In this lab, Encrypt seals a backup and
              Decrypt opens one. A grant can require labels such as Desk and Kind.</p>
            <p>We model a single AWS Key Management Service (KMS) key. The editor describes which grants should
              remain after the change. No other permissions are part of this case.</p>
          </details>
        </section>
      </div>
      <div className="km-tip">
        <b>Start with the seven receipts.</b> Find the first successful read outside the request. Then identify
        the grant that allowed it. These are fictional operations. No keys or cloud account are involved.
      </div>
    </>
  )
}

function LastCheck({ s }: { s: KeyShift }) {
  const last = s.history.at(-1)
  if (!last || s.needsReview) return null
  return (
    <details className="km-last no-print">
      <summary>{s.partialHistory ? 'Last available check' : 'Last check'} · {last.score}/100
        {!s.report && ' · Draft not checked'}
      </summary>
      <div>
        {s.lastMisses.length ? <>Missed · {s.lastMisses.join(' · ')}</> : 'All eight checks passed.'}
        {' '}Run Check grants to test any changes on a fresh batch.
      </div>
    </details>
  )
}

function Evidence({ s, edit }: EditProps) {
  const [filter, show] = useState('All')
  const grants = useRef<HTMLHeadingElement>(null)
  const selected = useRef<HTMLInputElement>(null)
  function locate() {
    show('All')
    requestAnimationFrame(() => {
      selected.current?.focus({ preventScroll: true })
      selected.current?.closest('label')?.scrollIntoView({ block: 'center' })
    })
  }
  const chosen = s.baseline.find(row => row.id === s.draft.event)
  const rows = s.baseline.filter(row => filter === 'All' || row.outcome === filter)
  const retry = s.baseline.find(row => row.duty === 'retry')!
  return (
    <>
      <div className="km-intro">
        <h1>Which read went too far?</h1>
        <p>Only Restore should open {s.desk} backups. Each receipt shows the labels the job sent with its request.</p>
      </div>
      <LastCheck s={s} />
      <div className="km-evidence">
        <section className="card pad km-log" aria-labelledby="receipts-title">
          <div className="row km-heading">
            <h2 id="receipts-title">Original receipts · UTC</h2>
            <label className="km-filter">Outcome
              <select value={filter} onChange={e => show(e.target.value)}>
                {['All', 'Opened', 'Sealed', 'Denied', 'Context mismatch'].map(value =>
                  <option key={value} disabled={value !== 'All' && !s.baseline.some(row => row.outcome === value)}>{value}</option>)}
              </select>
            </label>
          </div>
          <fieldset className="km-receipts" onKeyDown={revealChoice}>
            <legend>Select the first unexpected successful Decrypt.</legend>
            {rows.map(row => (
              <label className="km-receipt" key={row.id} data-receipt={row.id}>
                <input type="radio" ref={chosen?.id === row.id ? selected : undefined} name="receipt" value={row.id} checked={s.draft.event === row.id}
                  onChange={() => edit({ event: row.id })} />
                <span className="km-id"><b>{row.id}</b><small>{row.time}</small></span>
                <span className="km-job">{row.actor}{' '}<small>{row.operation}</small></span>
                <Labels labels={row.context} />
                <Decision value={row.outcome} />
              </label>
            ))}
          </fieldset>
          <div className="row km-count">
            <small role="status">{rows.length} of {s.baseline.length} receipts · {chosen ? 'Selected ' + chosen.id : 'No receipt selected'}</small>
            {chosen && !rows.includes(chosen)
              ? <button className="link" onClick={locate}>Show selected receipt</button>
              : <button className="link km-compare" onClick={() => jumpTo(grants.current)}>Go to grants</button>}
          </div>
          <details className="km-explain">
            <summary>Why did {retry.id} fail with a matching grant?</summary>
            <p>The request omitted the stored Part label. A grant can authorize a request, but the job still needs
              the complete original context to open the copy. No data opened on this retry.</p>
            <div><b>Stored</b><Labels labels={retry.stored} /></div>
            <div><b>Requested</b><Labels labels={retry.context} /></div>
          </details>
        </section>
        <section className="card pad km-original" aria-labelledby="grants-title">
          <h2 id="grants-title" ref={grants} tabIndex={-1}>Original grants</h2>
          <p>Match the reader and operation to an active grant. Check its labels. One matching grant is enough.</p>
          {chosen && (
            <div className="km-cited">
              <span><strong>{chosen.id}</strong> {chosen.actor} · {chosen.operation}</span>
              <Decision value={chosen.outcome} />
              <Labels labels={chosen.context} />
              <button className="link" onClick={locate}>Find in list</button>
            </div>
          )}
          <fieldset className="km-options" onKeyDown={revealChoice}>
            <legend>Which grant allowed the first unexpected read?</legend>
            {grantIds.map(id => (
              <label key={id}>
                <input type="radio" name="grant" value={id} checked={s.draft.grant === id}
                  onChange={() => edit({ grant: id })} />
                <span><b>{s.grants[id]}</b><small>{grantScope(id, s.starter, s.desk)}</small></span>
                <span className="km-state">{s.starter[id] ? 'Active' : 'Inactive'}</span>
              </label>
            ))}
          </fieldset>
        </section>
      </div>
      <KmsEvidence s={s} />
    </>
  )
}

function Grants({ s, edit, status, evidence }: EditProps & { status: SaveStatus; evidence: () => void }) {
  const [changes, filter] = useState(false)
  const [downloaded, showInstructions] = useState<{ filename: string; draft: KeyShift['draft'] }>()
  const controls = useRef<HTMLHeadingElement>(null)
  const results = useRef<HTMLHeadingElement>(null)
  const plan = s.draft
  const cited = plan.event && plan.grant
  const edited = Object.entries(s.starter).some(([key, value]) => plan[key as keyof typeof plan] !== value)
  const original = grantScope('recovery', s.starter, s.desk)
  const scopeChanged = plan.recovery && original !== grantScope('recovery', plan, s.desk)
  const preview = s.preview.map((row, i) => {
    const before = s.baseline[i]
    const changed = row.outcome !== before.outcome
    const grantsOnly = !changed && row.grants.join() !== before.grants.join()
    return { row, before, changed, grantsOnly }
  })
  const differences = preview.filter(row => row.changed || row.grantsOnly)
  const grantsOnlyCount = differences.filter(row => row.grantsOnly).length
  const displayed = changes ? differences : preview
  return (
    <>
      <div className="km-intro">
        <h1>Plan the next restore</h1>
        <p>Keep both {s.desk} backup reads and the next write working. Exclude the manifest, other desks and the retired Exporter.</p>
      </div>
      <div className="km-finding">
        <span>{cited ? 'Your finding' : 'Incomplete finding'} · {plan.event || 'No receipt'} · {plan.grant ? s.grants[plan.grant] : 'No grant'}</span>
        <button className="link" onClick={evidence}>Review evidence</button>
      </div>
      {isKmsDraft && s.attempt === 1 && !s.history.length && !s.needsReview && (
        <div className="km-tip">Draft loaded in a temporary demo. Check your evidence and grants before grading.</div>
      )}
      <LastCheck s={s} />
      <div className="km-plan">
        <section className="card pad">
          <div className="row">
            <h2 ref={controls} tabIndex={-1}><KeyRound /> Proposed grants</h2>
            <button className="link km-jump" onClick={() => jumpTo(results.current)}>Jump to preview</button>
          </div>
          <p>Keep each permission you still need. The draft describes the final set of grants.</p>
          <div className="km-options km-controls">
            {grantIds.map(id => (
              <div key={id}>
                <label>
                  <input type="checkbox" checked={plan[id]} onChange={e => edit({ [id]: e.target.checked })} />
                  <span>
                    <b>{s.grants[id]} grant</b>
                    <small>{grantScope(id, plan, s.desk)}</small>
                    {id === 'recovery' && scopeChanged && <small className="km-was">Original · {original}</small>}
                  </span>
                  {plan[id] !== s.starter[id] && <span className="km-state">{plan[id] ? 'Added' : 'Removed'}</span>}
                </label>
                {id === 'recovery' && (
                  <fieldset className="km-constraint" onKeyDown={revealChoice} disabled={!plan.recovery}>
                    <legend>Recovery context</legend>
                    <label><input type="checkbox" checked={plan.desk} onChange={e => edit({ desk: e.target.checked })} />
                      Require Desk={s.desk}</label>
                    <label><input type="checkbox" checked={plan.kind} onChange={e => edit({ kind: e.target.checked })} />
                      Require Kind=backup</label>
                    <label><input type="radio" name="match" checked={plan.match === 'subset'}
                      onChange={() => edit({ match: 'subset' })} />
                      <span><b>Subset</b><small>Require these pairs. Extra pairs are allowed.</small></span></label>
                    <label><input type="radio" name="match" checked={plan.match === 'equals'}
                      onChange={() => edit({ match: 'equals' })} />
                      <span><b>Equals</b><small>Require exactly these pairs.</small></span></label>
                    {!plan.desk && !plan.kind && plan.recovery &&
                      <small className="km-caution" role="status">No pairs selected. Any context can match.</small>}
                  </fieldset>
                )}
              </div>
            ))}
          </div>
          <div className="row km-plan-actions">
            <button className="link" disabled={!edited} onClick={() => edit(s.starter)}>Restore original grants</button>
            {status !== 'unsaved' && <button className="link" onClick={() => {
              showInstructions({ filename: downloadPlan(s), draft: plan })
            }}>Download draft</button>}
          </div>
          {downloaded && <div className="km-continue" role="status">
            {sameJson(downloaded.draft, plan)
              ? <KmsFileHelp kind="draft" filename={downloaded.filename} />
              : <p>The downloaded copy predates your edits. Download again to keep the current plan.</p>}
          </div>}
        </section>
        <section className="card pad km-preview" aria-busy={status === 'saving'}>
          <div className="row">
            <h2 ref={results} tabIndex={-1}><LockKeyhole /> Receipt preview</h2>
            <button className="link km-jump" onClick={() => jumpTo(controls.current)}>Back to grants</button>
          </div>
          <p>Original → proposed. Compare which grants match, even when the result stays the same.</p>
          <div className="row km-filters">
            <label><input type="checkbox" checked={changes} onChange={e => filter(e.target.checked)} />Changes only</label>
            <small role="status">{status === 'unsaved' ? 'Save interrupted. Reload to refresh the preview.'
                : status === 'saving' ? 'Updating preview…' : grantsOnlyCount
                  ? 'Outcome changed · ' + (differences.length - grantsOnlyCount) + ' / Grants only · ' + grantsOnlyCount
                  : differences.length + ' of 7 changed'}</small>
          </div>
          {status === 'saved' && !displayed.length && <p>No change to these receipts. Clear the filter to see all seven.</p>}
          <div className="km-deltas" hidden={status === 'unsaved'} data-pending={status === 'saving'}>
            {displayed.map(({ row, before, grantsOnly }) => (
              <div key={row.id} className="km-delta">
                <div><b>{row.id} · {row.actor}</b> <small>{row.operation}</small></div>
                <div>
                  <Labels labels={row.context} />
                  {grantsOnly && <small className="km-same">Same outcome, different grants</small>}
                  {row.duty === 'retry' && <small>Stored copy also requires Part={row.stored.Part}</small>}
                </div>
                <div className="km-results">
                  <span><Decision value={before.outcome} /><small>{before.grants.map(g => s.grants[g]).join(' + ') || 'No grant'}</small></span>
                  <ArrowRight aria-label="becomes" />
                  <span><Decision value={row.outcome} /><small>{row.grants.map(g => s.grants[g]).join(' + ') || 'No grant'}</small></span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
      <p className="km-tip">Check grants uses a fresh batch. The seven original receipts stay unchanged.</p>
    </>
  )
}

export function Kms() {
  return (
    <BatchLab<KeyShift> path="kms" title="The Backup Key" workflow="Backup key workflow"
      editor="Grants" editorIcon={KeyRound} gradeAction="Check grants"
      Guide={KmsGuide} downloadDraft={downloadPlan}>
      {(s, page, edit, status, go, restart) => {
        if (page === 0) return <Briefing s={s} status={status} go={go} />
        if (page === 1) return <Evidence s={s} edit={edit} />
        if (page === 2) return <Grants s={s} edit={edit} status={status} evidence={() => go(1)} />
        return (
          <>
            <KmsDebrief s={s} go={go} />
            {s.report?.passed && status === 'saved' && (
              <div className="km-again no-print">
                <div>
                  <b>Try a different set of grants or repeat this shift.</b>
                  <small>{restartNotice()}</small>
                </div>
                <div className="group">
                  <a href="/">Back to dashboard</a>
                  {restart}
                </div>
              </div>
            )}
          </>
        )
      }}
    </BatchLab>
  )
}
