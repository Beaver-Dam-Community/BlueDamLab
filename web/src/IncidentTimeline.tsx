import { useState } from 'react'
import { Check, FileSearch, ReceiptText, ArrowRight } from 'lucide-react'
import type { Act, Session } from './Recovery'

export const fields = ['release', 'dock', 'crates', 'seal'] as const

// The incident clock is independent of S3's actual upload times and revision labels.
export function incidentTrail(s: Session) {
  const approval = s.signed + ':00'
  const saves = [...s.events].sort((a, b) => a[1].localeCompare(b[1]))
  let previous: Session['versions'][number] | undefined
  const rows = saves.map(([id, time, actor, key, ref]) => {
    const version = key === 'register.json' ? s.versions.find((v) => v.ref === ref) : undefined
    const before = previous
    const changes =
      version && before
        ? fields
            .filter((k) => before.content[k] !== version.content[k])
            .map((k) => k + ' ' + before.content[k] + ' → ' + version.content[k])
        : []
    if (version) previous = version
    const note = !version
      ? 'Separate object'
      : !before
        ? 'First recorded register'
        : changes.length
          ? changes.join(' · ')
          : 'No field changes'
    return { id, time, actor, key, ref, version, before, note }
  })
  return { rows, approval, approvalIndex: rows.filter((row) => row.time <= approval).length }
}

function Compare({ s, initial, baseline }: { s: Session; initial?: string; baseline?: string }) {
  const items = [{ ref: 'Receipt', content: s.receipt, version: '' }, ...s.versions]
  const [left, setLeft] = useState(baseline || 'Receipt')
  const [right, setRight] = useState(initial || s.choice || s.versions.at(-1)!.ref)
  const a = items.find((v) => v.ref === left)!
  const b = items.find((v) => v.ref === right)!
  const count = fields.filter((k) => a.content[k] !== b.content[k]).length
  function picker(name: string, item: typeof a, update: (value: string) => void) {
    return (
      <div>
        <label>
          {name}
          <select value={item.ref} onChange={(e) => update(e.target.value)}>
            {items.map((v) => (
              <option key={v.ref} value={v.ref}>
                {v.ref}
              </option>
            ))}
          </select>
        </label>
        {item.version && <code>{item.version}</code>}
      </div>
    )
  }
  return (
    <section className="card pad rr-pair" aria-label="Revision comparison">
      <div className="row">
        <h2>Compare revisions</h2>
        <b role="status">{count === 1 ? '1 field changed' : count + ' fields changed'}</b>
      </div>
      <small>
        Compare any two records without changing your answers. Selecting a register event above loads its
        previous save and its contents.
      </small>
      <div className="rr-pickers">
        {picker('Compare from', a, setLeft)}
        <ArrowRight aria-hidden="true" />
        {picker('Compare to', b, setRight)}
      </div>
      <table className="rr-change" aria-label="Field differences">
        <thead>
          <tr>
            <th scope="col">Field</th>
            <th scope="col">{left}</th>
            <th scope="col">{right}</th>
          </tr>
        </thead>
        <tbody>
          {fields.map((k) => {
            const changed = a.content[k] !== b.content[k]
            return (
              <tr key={k}>
                <th scope="row">{k}</th>
                <td>{a.content[k]}</td>
                <td className={changed ? 'rr-delta' : ''}>
                  {changed && <ArrowRight aria-label="Changed" />}
                  {b.content[k]}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </section>
  )
}

export function IncidentTimeline({ s, act }: { s: Session; act: Act }) {
  const { rows, approvalIndex } = incidentTrail(s)
  const selected = rows.find((row) => row.id === s.event)
  const receipt = (
    <li className="rr-approval">
      <ReceiptText /> <b>{s.signed} UTC</b> Receipt signed · RC-204
    </li>
  )
  const events = rows.map((row) => (
    <li key={row.id} className={row.version ? '' : 'rr-related'}>
      <button
        className="rr-event"
        disabled={s.env.phase === 'deleted'}
        aria-pressed={s.event === row.id}
        onClick={e => act('cite', row.id, undefined, e.currentTarget)}
      >
        <code>{row.id}</code>
        <span>{row.time}</span>
        <b>{row.actor}</b>
        <span>
          {row.key} · {row.ref}
        </span>
        {s.event === row.id ? <Check /> : <span />}
        <small>{row.note}</small>
      </button>
    </li>
  ))
  return (
    <>
      <section className="card pad rr-trail">
        <h2>
          <FileSearch />
          Which save introduced the discrepancy?
        </h2>
        <small>
          Incident timeline · 18 Nov 2026 UTC ·{' '}
          {s.env.phase === 'deleted'
            ? 'Saved findings are read-only.'
            : 'Select an event to record your finding.'}{' '}
          Changes compare consecutive saves of the same register.
        </small>
        <ol className="rr-incident" aria-label="Incident timeline">
          {events.slice(0, approvalIndex)}
          {receipt}
          {events.slice(approvalIndex)}
        </ol>
        <details>
          <summary>View event JSON</summary>
          {selected ? (
            <pre>
              {JSON.stringify(
                {
                  eventID: selected.id,
                  eventTime: '2026-11-18T' + selected.time + 'Z',
                  eventName: 'PutObject',
                  eventSource: 's3.amazonaws.com',
                  userIdentity: { sessionContext: { sessionIssuer: { userName: selected.actor } } },
                  requestParameters: { key: selected.key },
                  labRevision: selected.ref,
                  responseElements:
                    s.mode === 'aws' && selected.version?.version
                      ? { 'x-amz-version-id': selected.version.version }
                      : undefined,
                },
                null,
                2,
              )}
            </pre>
          ) : (
            <small>Select an event above.</small>
          )}
        </details>
      </section>
      <Compare
        key={s.event}
        s={s}
        initial={selected?.version?.ref}
        baseline={selected?.version && selected.before?.ref}
      />
    </>
  )
}
