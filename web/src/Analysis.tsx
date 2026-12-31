import { Download, ClipboardCheck } from 'lucide-react'
import { utc } from './ConsoleDesk'
import { useDesk } from './Workbench'
import type { CaseFile, Report, Attempt } from './model'

export function Analysis({ file, report, state }: { file: CaseFile; report: Report; state: Attempt }) {
  const { visit, patch } = useDesk()
  const route = state.history
    .slice()
    .reverse()
    .map((x) => x.score)
    .join(' → ')
  const last =
    state.previous?.checks
      .filter((c) => !c.passed)
      .map((c) => file.roles[c.role] + ' · ' + file.operations[c.duty].label) || []
  const retrospective = last.length
    ? 'Since the previous check, the following duties meet the roster again. ' + last.join(', ')
    : 'All six duties match the roster. Repeat both allowed and denied checks at the next handover.'
  const a = report.analysis
  if (!a) return null
  const scope = report.console
    ? 'Live AWS check · ' + report.console.region + ' · ' + utc(report.console.checked)
    : 'Local policy check'
  const summary = [
    ['Observed impact', a.summary],
    ['Root cause', a.cause],
    ['Additional exposure', a.exposure],
  ]
  const edits = a.edits.map(
    (e) =>
      (file.roles[e.name] || e.name) +
      ' · ' +
      e.change +
      ' ' +
      (e.group === 'policies' ? file.operations[e.item].label : e.item),
  )
  const exportReport = () => {
    const lines = [
      '# ' + a.ticket + ' · ' + file.title,
      '',
      file.company + ' · Scenario date · ' + a.date + ' UTC · Synthetic CloudTrail evidence',
      scope + ' · ' + report.score + '/100',
      '',
      ...summary.flatMap(([title, text]) => ['## ' + title, '', text, '']),
      '## Handoff to the release lead',
      '',
      visit.handoff.trim() ||
        'All six checks passed. Review the follow-up tasks before releasing the shipment.',
      '',
      '## Retrospective',
      '',
      route,
      '',
      retrospective,
      '',
      visit.reflection.trim(),
      '',
      '## Evidence timeline',
      '',
      ...a.timeline.map((e) => '- ' + [e.time, e.id, e.actor, e.action, e.target, e.eventID].join(' · ')),
      '',
      '## Policy changes',
      '',
      ...edits.map((e) => '- ' + e),
      '',
      '## Access verification',
      '',
      ...report.checks.map(
        (c) =>
          '- ' +
          [
            file.roles[c.role],
            file.operations[c.duty].label,
            'Original grants ' + (c.before.join(', ') || 'none'),
            'Current grants ' + (c.after.join(', ') || 'none'),
            c.observed,
            c.s3?.response,
          ]
            .filter(Boolean)
            .join(' · '),
      ),
      '',
      '## Follow-up',
      '',
      ...a.followUp.map((f) => '- [ ] ' + f),
      '',
    ]
    const url = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'iam-001-incident.md'
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return (
    <section className="card pad analysis">
      <div className="row">
        <h2>
          <ClipboardCheck />
          Post-incident report
        </h2>
        <button className="secondary" onClick={exportReport}>
          <Download />
          Download Markdown
        </button>
      </div>
      <p className="muted">
        {a.ticket} · Scenario date · {a.date} UTC · Synthetic CloudTrail evidence
        <br />
        {scope}
      </p>
      <div className="handoff">
        <label className="no-print">
          Handoff to the release lead
          <textarea
            value={visit.handoff}
            maxLength={1500}
            onChange={(e) => patch({ handoff: e.target.value })}
            placeholder="What can resume? What should the next shift verify?"
          />
        </label>
        <small className="no-print">Included in the Markdown download and printout. Nothing is sent automatically.</small>
        {visit.handoff.trim() && (
          <div className="paper-only">
            <h3>Handoff to the release lead</h3>
            <p className="paper-note">{visit.handoff.trim()}</p>
          </div>
        )}
        <h3>Response retrospective</h3>
        <p>
          {route} · {state.history.length} {state.history.length === 1 ? 'check' : 'checks'}
        </p>
        <p>{retrospective}</p>
        {visit.reflection.trim() && (
          <div className="paper-only">
            <h3>What to check earlier next time</h3>
            <p className="paper-note">{visit.reflection.trim()}</p>
          </div>
        )}
        <label className="no-print">
          What would you check earlier next time?
          <textarea
            value={visit.reflection}
            maxLength={1200}
            onChange={(e) => patch({ reflection: e.target.value })}
          />
        </label>
      </div>
      {summary.map(([title, text]) => (
        <div key={title}>
          <h3>{title}</h3>
          <p>{text}</p>
        </div>
      ))}
      <h3>Evidence timeline</h3>
      <ol>
        {a.timeline.map((e) => (
          <li key={e.id} title={e.eventID}>
            <code>
              {e.time} · {e.id}
            </code>{' '}
            <span>
              {e.actor} · <b>{e.action}</b> · {e.target}
            </span>
          </li>
        ))}
      </ol>
      <h3>Policy changes</h3>
      <ul>
        {edits.map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
      <h3>Follow-up</h3>
      <ul>
        {a.followUp.map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
    </section>
  )
}
