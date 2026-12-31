import { ArrowUpRight, Check, CircleAlert, History, RefreshCw } from 'lucide-react'
import type { Act, Session } from './Recovery'
import { fields } from './IncidentTimeline'

type Entry = {
  id: string
  original: string | null
  matches: string | null
  modified: string | null
}
export type Inventory = {
  observed: string
  current: string
  timeline: Entry[]
  intact: string[]
  versioning: boolean
  statusIntact: boolean
  markers: number
}

export function versionsLink(s: Session) {
  const { bucket, region } = s.env
  return (
    'https://s3.console.aws.amazon.com/s3/buckets/' +
    bucket +
    '?region=' +
    region +
    '&bucketType=general&showversions=true'
  )
}

const utc = (time: string) => new Date(time).toISOString().slice(0, 19).replace('T', ' ') + ' UTC'

function ChangeTable({ s, data }: { s: Session; data?: Inventory }) {
  const before = s.versions.at(-1)?.content
  const current = data?.timeline.find((v) => v.id === data.current)
  // Existing passing reports predate version inventory. They verified the exact receipt bytes.
  const after = data
    ? s.versions.find((v) => v.ref === current?.matches)?.content
    : s.report?.passed
      ? s.receipt
      : undefined
  if (!before) return null
  if (!after)
    return (
      <p className="bad">
        {data?.current
          ? 'The current file does not exactly match any training version. Check its contents and formatting.'
          : 'No register is current. Check the version list for missing files or a delete marker.'}
      </p>
    )
  return (
    <table className="rr-change">
      <caption>Register comparison</caption>
      <thead>
        <tr>
          <th scope="col">Field</th>
          <th scope="col">Before recovery</th>
          <th scope="col">Current</th>
          <th scope="col">Receipt</th>
        </tr>
      </thead>
      <tbody>
        {fields.map((k) => (
          <tr key={k}>
            <th scope="row">{k}</th>
            <td>{before[k]}</td>
            <td className={before[k] !== after[k] ? 'rr-delta' : ''}>
              {after[k]}
              {after[k] !== s.receipt[k] ? (
                <CircleAlert className="bad" aria-label="Differs from receipt" />
              ) : (
                before[k] !== after[k] && <Check aria-label="Changed to match receipt" />
              )}
            </td>
            <td>{s.receipt[k]}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function VersionTimeline({ s, data }: { s: Session; data: Inventory }) {
  let additions = 0
  const missing = s.versions.filter((v) => !data.intact.includes(v.ref))
  return (
    <>
      <div className="rr-metrics">
        <span>{data.timeline.length} register versions</span>
        <span>{data.intact.length}/3 originals intact</span>
        <span>{data.markers} delete markers</span>
        <span>{data.versioning ? 'Versioning on' : 'Versioning off'}</span>
        <span>{data.statusIntact ? 'status.json unchanged' : 'Check status.json'}</span>
      </div>
      {missing.length > 0 && (
        <p className="bad">Missing or changed originals · {missing.map((v) => v.ref).join(', ')}</p>
      )}
      <ChangeTable s={s} data={data} />
      <h3>Version timeline</h3>
      <small>
        Oldest first ·{' '}
        {s.mode === 'aws' ? 'S3 save times differ from the incident clock.' : 'Local practice order.'}
      </small>
      <ol className="rr-track">
        {data.timeline.map((v) => {
          const item = s.versions.find((x) => x.ref === v.matches)
          const label = v.original || (s.mode === 'aws' ? 'Upload' : 'Copy') + ' ' + ++additions
          const current = v.id === data.current
          return (
            <li key={v.id} className={current ? 'rr-latest' : ''}>
              <div className="row">
                <b>
                  {label} {current && <span className="level">Current</span>}
                </b>
                {v.modified && <small>{utc(v.modified)}</small>}
              </div>
              <small>
                {item
                  ? (v.original ? '' : 'Matches ' + item.ref + ' · ') +
                    item.content.dock +
                    ' dock · ' +
                    item.content.crates +
                    ' crates · ' +
                    item.content.seal
                  : 'Unrecognized contents'}
              </small>
              <code>{v.id}</code>
            </li>
          )
        })}
      </ol>
    </>
  )
}

export function changedSinceGrade(s: Session) {
  const r = s.report
  return (
    s.observation &&
    r &&
    (r.current !== s.observation.current ||
      r.versions !== s.observation.timeline.length ||
      r.markers !== s.observation.markers ||
      (r.inventory
        ? r.inventory.statusIntact !== s.observation.statusIntact ||
          r.inventory.versioning !== s.observation.versioning ||
          r.inventory.intact.join() !== s.observation.intact.join()
        : r.passed &&
          (!s.observation.statusIntact || !s.observation.versioning || s.observation.intact.length !== 3)))
  )
}

export function RecoveryReview({ s, act, debrief = false }: { s: Session; act: Act; debrief?: boolean }) {
  const live = s.mode === 'aws' && s.env.phase === 'ready'
  const data = s.observation || s.report?.inventory
  const r = s.report
  const changed = changedSinceGrade(s)
  const current = s.observation?.timeline.find((v) => v.id === s.observation?.current)
  const match = s.versions.find((v) => v.ref === current?.matches)
  const restored =
    current &&
    !current.original &&
    match &&
    fields.every((key) => match.content[key] === s.receipt[key]) &&
    data?.statusIntact &&
    data.versioning &&
    data.intact.length === s.versions.length &&
    !data.markers
  const complete = debrief && r?.passed && !changed
  if (!live && !data && !r?.passed) return null
  return (
    <section className="card pad rr-review">
      <div className="row">
        <h2>
          <History />
          {live && !complete ? 'Verify an upload' : 'Recovery record'}
        </h2>
        {live && (
          <div className="group">
            <a className="secondary" href={versionsLink(s)} target="_blank" rel="noreferrer">
              Reopen S3 versions <ArrowUpRight />
            </a>
            <button className="secondary" onClick={() => act('refresh')}>
              <RefreshCw />
              Refresh AWS state
            </button>
          </div>
        )}
      </div>
      {live && !complete && (
        <p>
          Closing the upload screen can hide older versions. Reopen the list or refresh here. Refresh reads S3
          without changing your score. Use <b>Check recovery</b> to grade the dispatch read.
        </p>
      )}
      {data && (
        <>
          <small role="status">
            {s.mode === 'local' ? 'Local snapshot' : s.observation ? 'AWS refresh' : 'Graded snapshot'} ·{' '}
            {utc(data.observed)}
          </small>
          {live && s.observation && restored && (!r || changed) ? (
            <div role="status" className="rr-recheck">
              <b>New upload matches {match.ref} and the signed receipt.</b>
              <span>
                {r && 'Last grade · ' + r.score + '/100. '}Choose Check recovery to test the dispatch reader
                and record a new score.
              </span>
            </div>
          ) : (
            changed && (
              <p role="alert" className="bad">
                The bucket differs from the graded snapshot. Run Check recovery again.
              </p>
            )
          )}
          <VersionTimeline s={s} data={data} />
        </>
      )}
      {!data && r?.passed && (
        <>
          <small>Last passing check · {utc(r.checked)}</small>
          <ChangeTable s={s} />
        </>
      )}
      {live && debrief && !complete && !changed && (
        <button className="link" onClick={() => act('grade', '', 3)}>
          Check recovery
        </button>
      )}
    </section>
  )
}

function LocalRecoveryLesson({ s }: { s: Session }) {
  const report = s.report!
  const inventory = report.inventory
  const passed = (name: string) => report.checks.some(c => c.name === name && c.passed)
  const missing = inventory && s.versions.filter(v => !inventory.intact.includes(v.ref))
  if (missing?.length) {
    return (
      <>
        <h2>Original evidence is missing</h2>
        <p>{passed('Dispatch reader')
          ? 'Dispatch can read the approved register, but the original history is incomplete.'
          : 'The ordinary dispatch read is still incorrect and the original history is incomplete.'}</p>
        <p>Missing original IDs · <code>{missing.map(v => v.version).join(', ')}</code></p>
        <p>
          Copying the same contents creates a different ID. Save this report before starting a new attempt.
          If you saved an earlier grade, use <b>Compare saved reports</b> under All incidents to see what changed.
        </p>
      </>
    )
  }
  if (!passed('Incident evidence') || !passed('Recovery source')) {
    return (
      <>
        <h2>Revisit the evidence</h2>
        <p>{passed('Dispatch reader')
          ? 'Dispatch already reads the approved register. Review your findings before making another copy.'
          : 'Trace the first conflicting save after approval and match a source version to the signed receipt.'}</p>
        <p>Use Evidence to review the event and the source separately. Selecting a source does not change the current file.</p>
      </>
    )
  }
  return (
    <>
      <h2>{passed('New current version') ? 'Check the contents of the copy' : 'Make a new current version'}</h2>
      <p>{passed('New current version')
        ? 'The new ID confirms a copy was made. The ordinary dispatch read still differs from the signed receipt.'
        : 'Your findings identify the approved source. Dispatch still reads the current version, regardless of the selection.'}</p>
      <p>Choose <b>Review recovery</b>, find the version you selected and use <b>Copy as current</b>.
        Leave all original versions in place and check the recovery again.</p>
    </>
  )
}

export function RecoveryLessons({ s }: { s: Session }) {
  if (!s.report) return null
  const stale = changedSinceGrade(s)
  if (s.mode === 'local' && !s.report.passed && !stale) {
    return <section className="card pad rr-lessons"><LocalRecoveryLesson s={s} /></section>
  }
  const passed = s.report.passed && !stale
  const save = s.events.find(([id]) => id === s.event)
  const incident = s.versions.find((v) => v.ref === save?.[4])?.content
  const field = incident && fields.find((k) => incident[k] !== s.receipt[k])
  const later = save && s.events.find((e) => e[3] === 'register.json' && e[1] > save[1])
  const latest = s.versions.at(-1)?.content
  const extra = latest && incident && fields.find((k) => incident[k] !== latest[k])
  return (
    <section className="card pad rr-lessons">
      <h2>{passed ? 'What happened and how to prevent it' : 'Plan your next check'}</h2>
      {passed && incident && save && field ? (
        <>
          <h3>Why dispatch paused the shipment</h3>
          <p>
            The {s.signed} UTC receipt matches {s.choice}. At {save[1]} UTC, the {save[2].toLowerCase()} saved{' '}
            {save[4]} to the same key ({save[0]}). The value for <b>{field}</b> changed from{' '}
            {s.receipt[field]} to {incident[field]}.
          </p>
          {later && latest && extra && (
            <p>
              At {later[1]} UTC, {later[0]} saved {later[4]}. It kept the incorrect {field} and changed{' '}
              <b>{extra}</b> from {incident[extra]} to {latest[extra]}. Dispatch read this later version.
            </p>
          )}
          <h3>Why a new version fixed it</h3>
          <p>
            The approved bytes are current again. The reader can fetch them without a version ID. Keeping the
            earlier saves preserves the evidence needed to reconstruct the incident.
          </p>
          <h3>Before the next release</h3>
          <p>
            Limit writes to the release workflow, withdraw temporary access after approval and alert on later
            changes to the register. Reconcile the dock, count and seal before resuming dispatch.
          </p>
        </>
      ) : (
        <p>
          Compare the receipt with each save, then check the current version ID. A new ID alone cannot prove
          the file contents are correct. Preserve earlier saves and use the failed checks above to guide your
          next step.
        </p>
      )}
    </section>
  )
}
