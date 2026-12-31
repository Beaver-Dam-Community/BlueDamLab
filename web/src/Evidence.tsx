import { useState, type KeyboardEvent } from 'react'
import { useDesk } from './Workbench'
import { cleanSearch, type SearchState } from './iamVisit'
import { ArrowRight, Check, ClipboardList, FileKey2, GitBranch, Logs, Search } from 'lucide-react'
import type { CaseFile, View } from './model'
import { toggle } from './model'
import { Desk } from './Desk'
import { AccessMap } from './Investigation'

export function Original({ file }: { file: CaseFile }) {
  const { visit } = useDesk()
  if (visit.support !== 'Easy')
    return (
      <section className="policy-docs pad">
        <small>Original shift policies · Synthetic ARNs</small>
        {Object.entries(file.original.policies).map(([name, duties]) => (
          <div key={name}>
            <h3>{name}</h3>
            <small>
              Attached to{' '}
              {Object.keys(file.roles)
                .filter((r) => file.original.assignments[r].includes(name))
                .map((r) => file.roles[r])
                .join(', ')}
            </small>
            <pre>
              {JSON.stringify(
                {
                  Version: '2012-10-17',
                  Statement: duties.map((d) => ({
                    Effect: 'Allow',
                    Action: 's3:' + file.operations[d].action,
                    Resource: 'arn:aws:s3:::' + file.bucket + '/' + file.operations[d].key,
                  })),
                },
                null,
                2,
              )}
            </pre>
          </div>
        ))}
      </section>
    )
  return (
    <section className="card pad">
      <h2>
        <FileKey2 />
        Original permissions
      </h2>
      <p className="muted">
        An assignment grants all actions in the attached policy. Grants from multiple policies add up.
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Policy</th>
              <th>Grants</th>
              <th>Assigned to</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(file.original.policies).map(([name, actions]) => (
              <tr key={name}>
                <td>
                  <code>{name}</code>
                </td>
                <td>{actions.map((a) => file.operations[a].label).join(', ')}</td>
                <td>
                  {Object.keys(file.roles)
                    .filter((r) => file.original.assignments[r].includes(name))
                    .map((r) => file.roles[r])
                    .join(', ')}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function SkipDiagram({ target, label }: { target: string; label: string }) {
  return (
    <button className="skip skip-findings" onClick={() => document.getElementById(target)?.focus()}>
      Skip to {label}
    </button>
  )
}

export function Evidence({ file, draft, edit, go }: View) {
  const { visit, patch } = useDesk()
  const { search, previous, support, hints } = visit
  const { query, service, late, denied, linked } = search
  const id = search.id || draft.event || file.trail[0].id
  const canTrace = support === 'Easy' && hints >= file.coaching.length
  const [trace, setTrace] = useState('')
  function change(update: Partial<SearchState>, remember = false) {
    setTrace('')
    patch({ search: { ...search, linked: '', ...update }, ...(remember ? { previous: search } : {}) })
  }
  function back() {
    if (previous) {
      setTrace('')
      patch({ search: previous, previous: undefined })
    }
  }
  const clear = () => change({ ...cleanSearch, desk: search.desk }, true)
  const rows = file.trail.filter(
    (e) =>
      (!linked || linked === e.id) &&
      (service === 'All' || e.service === service.toLowerCase()) &&
      (!late || e.time >= file.handover.end) &&
      (!denied || e.decision === 'deny') &&
      [
        e.id,
        e.time,
        e.role,
        file.roles[e.role],
        e.decision,
        e.duty && file.operations[e.duty].label,
        JSON.stringify(e.record),
      ]
        .join(' ')
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  )
  const event = rows.find((e) => e.id === id) || rows[0]
  const openRecord = (ref: string) => {
    change({ ...cleanSearch, desk: search.desk, id: ref, linked: ref }, true)
    requestAnimationFrame(() => document.getElementById('trail')?.scrollIntoView({ block: 'start' }))
  }
  function browse(key: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (key.altKey || key.ctrlKey || key.metaKey || key.shiftKey) return
    let next: number
    switch (key.key) {
      case 'ArrowUp': next = Math.max(0, index - 1); break
      case 'ArrowDown': next = Math.min(rows.length - 1, index + 1); break
      case 'Home': next = 0; break
      case 'End': next = rows.length - 1; break
      default: return
    }
    key.preventDefault()
    if (next === index) return
    // Preview only. The learner must explicitly choose or cite a record.
    change({ id: rows[next].id, linked })
    key.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>('.event')[next]?.focus()
  }
  const cited = draft.citations.includes(event?.id)
  return (
    <>
      <div className="heading">
        <h1>Shift evidence</h1>
        <p>
          Investigate a synthetic CloudTrail export. All times are UTC. These records stay the same in AWS
          mode.
        </p>
      </div>
      <section className="notice">
        <ClipboardList />
        <div>
          <b>{file.handover.id} · Emergency coverage</b> <code>{file.handover.window}</code>
          <p>{file.handover.note}</p>
        </div>
      </section>
      <Desk file={file} open={openRecord} />
      <section className="card logs" id="trail">
        <div className="row title">
          <h2>
            <Logs />
            CloudTrail records
          </h2>
          <label className="search">
            <Search />
            <input
              type="search"
              aria-label="Search activity"
              placeholder="Filter events"
              maxLength={200}
              value={query}
              onChange={(e) => change({ query: e.target.value }, !!linked)}
            />
          </label>
        </div>
        <div className="filters">
          <div className="segments">
            {['All', 'IAM', 'S3'].map((x) => (
              <button key={x} aria-pressed={service === x} onClick={() => change({ service: x }, true)}>
                {x}
              </button>
            ))}
          </div>
          <label>
            <input type="checkbox" checked={late} onChange={() => change({ late: !late }, true)} /> After
            handover
          </label>
          <label>
            <input type="checkbox" checked={denied} onChange={() => change({ denied: !denied }, true)} />{' '}
            Denied only
          </label>
        </div>
        <div className="filter-state">
          <small>
            {rows.length} / {file.trail.length} events
          </small>
          {rows.length > 1 && (
            <small id="browse-events">Use Up and Down to inspect events. Tab moves to details.</small>
          )}
          {linked && <button onClick={() => change({}, true)}>Record · {linked} ×</button>}
          {service !== 'All' && <button onClick={() => change({ service: 'All' }, true)}>{service} ×</button>}
          {query && <button onClick={() => change({ query: '' }, true)}>Search · {query} ×</button>}
          {late && <button onClick={() => change({ late: false }, true)}>After handover ×</button>}
          {denied && <button onClick={() => change({ denied: false }, true)}>Denied ×</button>}
          {(linked || query || late || denied || service !== 'All') && (
            <button className="link" onClick={clear}>
              Clear all
            </button>
          )}
          {previous && (
            <button className="link back-results" onClick={back}>
              Previous results
            </button>
          )}
        </div>
        <div className="log-layout">
          <div
            className="event-list"
            tabIndex={-1}
            role={rows.length ? 'toolbar' : undefined}
            aria-label={rows.length ? 'CloudTrail events' : undefined}
            aria-orientation={rows.length ? 'vertical' : undefined}
            aria-describedby={rows.length > 1 ? 'browse-events' : undefined}
          >
            {rows.map((e, index) => (
              <button
                key={e.id}
                className="event"
                aria-pressed={event.id === e.id}
                aria-label={[e.id, e.time, e.action, e.service.toUpperCase(), file.roles[e.role] || e.role,
                  e.decision, draft.event === e.id || draft.citations.includes(e.id) ? 'Selected evidence' : '']
                  .filter(Boolean).join(' · ')}
                tabIndex={event.id === e.id ? 0 : -1}
                onKeyDown={(key) => browse(key, index)}
                onClick={() => change({ id: e.id, linked }, true)}
              >
                <code>{e.time}</code>
                <span>
                  <b>{e.action}</b>
                  <small>
                    {e.service.toUpperCase()} · {file.roles[e.role] || e.role}{' '}
                    {e.decision === 'deny' && <span className="bad"> · Denied</span>}
                  </small>
                </span>
                <code>
                  {(draft.event === e.id || draft.citations.includes(e.id)) && <Check aria-hidden="true" />}
                  {e.id}
                </code>
              </button>
            ))}
            {!rows.length && (
              <p className="pad">
                No matching events.{' '}
                <button className="link" onClick={clear}>
                  Clear filter
                </button>
              </p>
            )}
          </div>
          {event && (
            <div className="detail">
              <div className="row">
                <code>{event.id}</code>
                <span className={event.decision}>{event.decision}</span>
              </div>
              <dl>
                {Object.entries({
                  Time: event.record.eventTime,
                  'Session issuer': file.roles[event.role] || event.role,
                  Action: event.service + ':' + event.action,
                  ...(event.service === 'iam'
                    ? {
                        ...(event.policy ? { Policy: event.policy } : {}),
                        ...(event.target ? { Role: event.target } : {}),
                      }
                    : {
                        Bucket: event.record.requestParameters.bucketName,
                        Object: event.record.requestParameters.key,
                      }),
                  Region: event.record.awsRegion,
                  Source: event.record.sourceIPAddress,
                }).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
              {event.duty ? (
                <button
                  className="secondary"
                  aria-pressed={draft.event === event.id}
                  onClick={() => edit({ ...draft, event: event.id })}
                >
                  {draft.event === event.id ? 'Selected for findings' : 'Use as evidence'}
                </button>
              ) : event.service === 'iam' ? (
                <button
                  className="secondary"
                  aria-pressed={cited}
                  onClick={() => edit({ ...draft, citations: toggle(draft.citations, event.id) })}
                >
                  {cited ? 'Remove citation' : 'Cite IAM record'}
                </button>
              ) : (
                <small>Outside the two desks’ assigned operations.</small>
              )}
              {event.duty && !canTrace && support === 'Easy' && (
                <small className="trace-help">
                  Optional request tracing unlocks with hint {file.coaching.length}.
                </small>
              )}
              {event.duty && canTrace && (
                <button
                  className="link trace"
                  onClick={() => {
                    setTrace(event.id)
                    requestAnimationFrame(() =>
                      document.getElementById('trace-map')?.scrollIntoView({ block: 'start' }),
                    )
                  }}
                >
                  Trace request <GitBranch />
                </button>
              )}
              <details className="raw" key={event.id}>
                <summary>Raw CloudTrail JSON</summary>
                <pre>{JSON.stringify(event.record, null, 2)}</pre>
              </details>
            </div>
          )}
        </div>
        <div className="row log-end">
          <small>
            Synthetic trail · {rows.length} of {file.trail.length} events
          </small>
        </div>
      </section>
      {support !== 'Hard' && (
        <div id="trace-map">
          <SkipDiagram target="record-findings" label="Record findings" />
          <AccessMap
            key={canTrace ? trace : ''}
            file={file}
            event={canTrace ? file.events.find((e) => e.id === trace) : undefined}
          />
        </div>
      )}
      <details className="fold">
        <summary>Original permissions</summary>
        <Original file={file} />
      </details>
      <div className="dock">
        <button className="link" onClick={() => go(0)}>
          Back
        </button>{' '}
        <button id="record-findings" className="primary" onClick={() => go(2)}>
          Record findings <ArrowRight />
        </button>
      </div>
    </>
  )
}

export function Findings({ file, draft, edit, go }: View) {
  const { visit } = useDesk()
  return (
    <>
      <div className="heading">
        <h1>Investigation findings</h1>
        <p>
          Use the original policy assignments to explain the event. Editing the policy later will not change
          your evidence.
        </p>
      </div>
      <section className="card pad">
        <h2>
          <GitBranch />
          What happened?
        </h2>
        <label className="field">
          Which request crossed the duty boundary?
          <select value={draft.event} onChange={(e) => edit({ ...draft, event: e.target.value })}>
            <option value="">Choose a shift event</option>
            {file.events.map((e) => (
              <option key={e.id} value={e.id}>
                {e.id} · {e.time} · {file.roles[e.role]} · {file.operations[e.duty].label}
              </option>
            ))}
          </select>
        </label>
        <fieldset>
          <legend>Which assigned policies granted that request? Select every source.</legend>
          <div className="choices">
            {Object.keys(file.original.policies).map((name) => (
              <label key={name}>
                <input
                  type="checkbox"
                  checked={draft.sources.includes(name)}
                  onChange={() => edit({ ...draft, sources: toggle(draft.sources, name) })}
                />
                <code>{name}</code>
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset className="citations">
          <legend>Which IAM changes enabled the request? Cite every contributing record.</legend>
          {file.trail
            .filter((e) => e.service === 'iam')
            .map((e) => (
              <label className="radio" key={e.id}>
                <input
                  type="checkbox"
                  aria-label={'Cite ' + e.id}
                  checked={draft.citations.includes(e.id)}
                  onChange={() => edit({ ...draft, citations: toggle(draft.citations, e.id) })}
                />
                <code>
                  {e.id} · {e.time}
                </code>
                <span>
                  {e.action} · {e.policy || e.target} {e.policy && e.target && ' → ' + e.target}{' '}
                  {e.decision === 'deny' && ' · Denied'}
                </span>
              </label>
            ))}
        </fieldset>
      </section>
      {visit.support !== 'Hard' && (
        <>
          <SkipDiagram target="edit-permissions" label="Edit permissions" />
          <AccessMap file={file} />
        </>
      )}
      <details className="fold">
        <summary>Original permissions</summary>
        <Original file={file} />
      </details>
      <div className="dock">
        <button className="link" onClick={() => go(1)}>
          Reopen shift log
        </button>
        <button id="edit-permissions" className="primary" onClick={() => go(3)}>
          Edit permissions <ArrowRight />
        </button>
      </div>
    </>
  )
}
