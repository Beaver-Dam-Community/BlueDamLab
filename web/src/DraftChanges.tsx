import type { CaseFile } from './model'

export type AnswerLabels = {
  file?: Pick<CaseFile, 'roles' | 'operations' | 'guardrails'>
  causes?: Record<string, string>
  grants?: Record<string, string>
}

type Values = Record<string, unknown>

function values(input: unknown): Values {
  return input && typeof input === 'object' && !Array.isArray(input) ? input as Values : {}
}

function describe(value: unknown, label?: (id: string) => string) {
  if (typeof value === 'boolean') return value ? 'On' : 'Off'
  if (value === '') return 'Empty'
  if (typeof value === 'string') return label?.(value) || value
  if (Array.isArray(value) && value.every(item => typeof item === 'string')) {
    return value.map(item => label?.(item) || item).join(', ') || 'None'
  }
  return 'Check the backup data'
}

export function DraftChanges({ saved, backup, file, causes, grants }: AnswerLabels & {
  saved: object | undefined
  backup: object
}) {
  const before = values(saved)
  const after = values(backup)
  const rows: { name: string; saved: string; backup: string }[] = []
  function add(name: string, a: unknown, b: unknown, label?: (id: string) => string) {
    if (JSON.stringify(a) !== JSON.stringify(b)) {
      rows.push({ name, saved: describe(a, label), backup: describe(b, label) })
    }
  }
  if (file) {
    add('Recorded request', before.event, after.event)
    add('Grant sources', before.sources, after.sources)
    add('IAM citations', before.citations, after.citations)
    add('Next handover', before.guardrail, after.guardrail,
      id => file.guardrails.find(g => g.id === id)?.label || id)
    for (const section of ['policies', 'assignments']) {
      const old = values(values(before.policy)[section])
      const next = values(values(after.policy)[section])
      for (const key of Object.keys(old)) {
        if (section === 'policies') {
          add('Actions in ' + key, old[key], next[key], id => file.operations[id]?.label || id)
        } else {
          add('Policies for ' + (file.roles[key] || key), old[key], next[key])
        }
      }
    }
  } else if (grants) {
    add('First unexpected read', before.event, after.event)
    add('Grant behind the read', before.grant, after.grant, id => typeof grants[id] === 'string' ? grants[id] : id)
    for (const [key, name] of Object.entries(grants)) add(name + ' grant', before[key], after[key])
    add('Recovery match', before.match, after.match)
    add('Require Desk', before.desk, after.desk)
    add('Require Kind', before.kind, after.kind)
  } else if (causes) {
    add('First missing record', before.event, after.event)
    add('Root cause', before.cause, after.cause, id => typeof causes[id] === 'string' ? causes[id] : id)
    add('Management events', before.management, after.management)
    add('Object reads', before.read, after.read)
    add('Object writes', before.write, after.write)
    add('Object ARN starts with', before.prefix, after.prefix)
  }
  return (
    <details className="backup-preview">
      <summary>Preview unsaved answers{rows.length ? ' · ' + rows.length + ' changed' : ''}</summary>
      {rows.length ? rows.map(row => (
        <div className="backup-change" key={row.name}>
          <strong>{row.name}</strong>
          <dl>
            <dt>Saved</dt><dd>{row.saved}</dd>
            <dt>Backup</dt><dd>{row.backup}</dd>
          </dl>
        </div>
      )) : <p>Check the full backup before deciding which version to keep.</p>}
      <details>
        <summary>Backup JSON</summary>
        <pre>{JSON.stringify(backup, null, 2)}</pre>
      </details>
    </details>
  )
}
