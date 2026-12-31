import { useDesk } from './Workbench'
import { useState } from 'react'
import { Lightbulb, Network } from 'lucide-react'
import type { CaseFile, Policy } from './model'

export function Hints({ file }: { file: CaseFile }) {
  const { visit, patch } = useDesk()
  const max = visit.support === 'Easy' ? file.coaching.length : 1
  const count = Math.min(visit.hints, max)
  const reveal = (hints: number) => patch({ hints })
  return (
    <details className="coaching">
      <summary>
        <Lightbulb /> Investigation hints · {count}/{max}
      </summary>
      <small>Open one clue at a time. Hints do not affect your score.</small>
      {file.coaching.slice(0, count).map((hint, i) => (
        <p key={hint.title}>
          <b>
            {i + 1}. {hint.title}
          </b>{' '}
          {hint.text}
        </p>
      ))}
      {count === max && visit.support === 'Easy' && (
        <small>Path tracing unlocked. Select an S3 request in Evidence and choose Trace request.</small>
      )}
      {count < max && (
        <button className="link" onClick={() => reveal(count + 1)}>
          Reveal hint {count + 1}
        </button>
      )}
    </details>
  )
}

export function grants(model: Policy, role: string, duty: string) {
  return model.assignments[role].filter((p) => model.policies[p].includes(duty)).sort()
}

export function AccessMap({
  file,
  current,
  snapshot = false,
  event,
}: {
  file: CaseFile
  current?: Policy
  snapshot?: boolean
  event?: CaseFile['events'][number]
}) {
  const [focus, select] = useState('')
  const [tracing, trace] = useState(!!event)
  const routes = event ? grants(file.original, event.role, event.duty) : []
  const [mode, switchMode] = useState(current ? 'Changes' : 'Before')
  const after = snapshot ? 'Checked' : 'Draft'
  const { original, roles, operations } = file
  const columns = [Object.keys(roles), Object.keys(original.policies), Object.keys(operations)]
  const names: Record<string, string> = {
    ...roles,
    ...Object.fromEntries(columns[2].map((k) => [k, operations[k].key])),
  }
  const label = (id: string) => names[id] || id
  const y = (id: string, col: number) => ((columns[col].indexOf(id) + 0.5) * 240) / columns[col].length
  const edges = ['assignments', 'policies'].flatMap((section, col) =>
    columns[col].flatMap((from) => {
      const key = section as keyof Policy
      const before = original[key][from],
        next = (current || original)[key][from]
      return columns[col + 1]
        .filter((to) =>
          mode === 'Before'
            ? before.includes(to)
            : mode === after
              ? next.includes(to)
              : before.includes(to) || next.includes(to),
        )
        .map((to) => {
          const kind =
            mode !== 'Changes'
              ? 'same'
              : !next.includes(to)
                ? 'removed'
                : !before.includes(to)
                  ? 'added'
                  : 'same'
          const x = 225 + 333 * col,
            a = y(from, col),
            b = y(to, col + 1)
          return {
            from,
            to,
            kind,
            path: `M${x} ${a} C${x + 60} ${a} ${x + 57} ${b} ${x + 117} ${b}`,
          }
        })
    }),
  )
  const direct = edges.filter((e) => e.from === focus || e.to === focus)
  const active = (e: (typeof edges)[number]) =>
    tracing && event
      ? (e.from === event.role && routes.includes(e.to)) || (routes.includes(e.from) && e.to === event.duty)
      : !focus || direct.includes(e) || direct.some((d) => d.from === e.to || d.to === e.from)
  return (
    <section className="card pad access-map">
      <div className="row">
        <h2>
          <Network />
          Permission paths
        </h2>
        {current && (
          <div className="segments">
            {['Before', after, 'Changes'].map((m) => (
              <button key={m} aria-pressed={mode === m} onClick={() => switchMode(m)}>
                {m}
              </button>
            ))}
          </div>
        )}
      </div>
      <p className="muted">
        {snapshot
          ? 'Last graded AWS policy snapshot. '
          : current
            ? 'Local policy preview. '
            : 'Original shift configuration. '}
        Select a role, policy or object to trace its connections.
      </p>
      {event && (
        <div className="trace-info">
          <div className="row">
            <b>
              {event.id} · {event.time} UTC
            </b>
            <button
              className="link"
              onClick={() => {
                select('')
                trace(!tracing)
              }}
            >
              {tracing ? 'Show all paths' : 'Trace request'}
            </button>
          </div>
          <small>
            {file.roles[event.role]} → {event.action} · {file.operations[event.duty].key}
          </small>
          {tracing && (
            <small>
              Follow the highlighted connections. This diagram shows the original shift snapshot. Check the
              ticket for authorization at the event time.
            </small>
          )}
        </div>
      )}
      <div className="path-scroll" tabIndex={0} aria-label="Permission diagram">
        <div className="path-board">
          <svg viewBox="0 0 900 240" preserveAspectRatio="none" aria-hidden="true">
            {edges.map((e) => (
              <path key={e.from + e.to} d={e.path} className={e.kind} opacity={active(e) ? 1 : 0.13} />
            ))}
          </svg>
          {columns.map((list, c) => (
            <div className="path-nodes" key={c} style={{ left: 1 + 37 * c + '%' }}>
              <small>{['IAM roles', 'Managed policies', 'S3 objects'][c]}</small>
              {list.map((id) => (
                <button
                  key={id}
                  style={{ top: y(id, c) - 26 }}
                  aria-pressed={
                    focus === id ||
                    !!(tracing && event && (id === event.role || id === event.duty || routes.includes(id)))
                  }
                  onClick={() => {
                    trace(false)
                    select(focus === id ? '' : id)
                  }}
                >
                  {label(id)}
                  {c === 2 && <small>{operations[id].action}</small>}
                </button>
              ))}
            </div>
          ))}
        </div>
      </div>
      {mode === 'Changes' && (
        <small className="path-key">
          Solid · Retained <span className="bad">Dashed · Removed</span>{' '}
          <span className="good">Bold · Added</span>
        </small>
      )}
      <small aria-live="polite">
        {focus &&
          (direct.length
            ? direct
                .map(
                  (e) => label(e.from) + ' → ' + label(e.to) + (e.kind === 'same' ? '' : ' (' + e.kind + ')'),
                )
                .join(' · ')
            : label(focus) + ' has no connections.')}
      </small>
      {current && mode === 'Changes' && (
        <div className="scroll">
          <table className="delta">
            <thead>
              <tr>
                <th>Role and duty</th>
                <th>Before</th>
                <th>{after}</th>
              </tr>
            </thead>
            <tbody>
              {columns[0].flatMap((role) =>
                columns[2].map((duty) => {
                  const a = grants(original, role, duty),
                    b = grants(current, role, duty)
                  const changed = a.join() !== b.join()
                  return (
                    <tr key={role + duty}>
                      <td>
                        {roles[role]}
                        <small>{operations[duty].label}</small>
                      </td>
                      <td>
                        {a.length ? 'Allow' : 'Deny'}
                        <small>{a.join(', ') || 'No grants'}</small>
                      </td>
                      <td className={changed ? 'changed' : ''}>
                        <b>{b.length ? 'Allow' : 'Deny'}</b>
                        {changed && (
                          <small>
                            {a.length && b.length
                              ? 'Still allowed'
                              : b.length
                                ? 'Access added'
                                : 'Access removed'}
                          </small>
                        )}
                        <small>{b.join(', ') || 'No grants'}</small>
                      </td>
                    </tr>
                  )
                }),
              )}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
