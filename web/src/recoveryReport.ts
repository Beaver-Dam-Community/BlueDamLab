import type { Session } from './Recovery'
import { historyWarning, lastCheck, scoreLine } from './scoreHistory'
import { fields, incidentTrail } from './IncidentTimeline'

export type Format = 'json' | 'html'
export function reportName(s: Session, format: Format) {
  const time = (s.env.ended || s.report?.checked || '').slice(0, 19).replace(/[-:]/g, '')
  const run = s.env.bucket?.slice(-8) || s.receipt.seal
  const number = lastCheck(s.history)
  const check = number === null ? 'r' + s.revision : 'g' + number
  const suffix = s.mode === 'local' && s.report
    ? '-score' + s.report.score
    : s.env.phase === 'deleted' ? '-closed' : ''
  return `s3-003-${s.mode}-${run}-a${s.attempt}-${check}-${time}Z${suffix}.${format}`
}

function snapshot(s: Session) {
  const { mode, attempt, receipt, signed, events, versions, report, history, env } = s
  const cleanup =
    env.phase === 'deleted'
      ? { bucket: env.bucket, region: env.region, ended: env.ended, ...env.cleanup }
      : undefined
  const replay = mode === 'local' ? { schema: 'bluedamlab.s3.v1', replay: s.replay } : {}
  const partial = s.partialHistory ? { partialHistory: true, revision: s.revision } : {}
  return { scenario: 's3-003', mode, attempt, receipt, signed, events, versions, report, history, cleanup, ...replay, ...partial }
}

const style = `
*{box-sizing:border-box}body{margin:auto;max-width:960px;padding:4vw;color:#163538;font:16px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
header{background:#123536;color:white;padding:1.5rem;border-radius:12px}
header p,h1{margin:0}header p:first-child{font-size:13px;letter-spacing:.04em}header p:last-child{font-size:18px;margin-top:.6rem}
strong{font-size:1.35em}p{margin:.5rem 0}.pass{color:#00624f;font-weight:700}.diff{color:#894221;background:#fff1db;font-weight:700}h1{font-size:clamp(22px,4vw,36px)}h2{margin:1.7rem 0 .4rem;font-size:20px;break-after:avoid}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;vertical-align:top;padding:.6rem;border-bottom:1px solid #cbdad6}
th{background:#e9f4ef}tr{break-inside:avoid}td:last-child{max-width:34ch}tr:nth-child(even){background:#f6f9f8}
@media screen and (max-width:620px){thead{display:none}tr,td{display:block}td{display:grid;grid-template-columns:34% 1fr;gap:8px}td:before{content:attr(data-label);font-weight:600}td:last-child{max-width:none}table,tbody{display:block}tr{margin-bottom:1em}}
@media print{body{padding:0;font-size:11pt}header{color:#123536;background:white;padding:0}table{font-size:9pt}td,th{padding:4pt}}
`

function htmlReport(s: Session) {
  const { mode, attempt, receipt, signed, report: grade, history, cleanup, versions } = snapshot(s)
  const { rows, approval, approvalIndex } = incidentTrail(s)
  // All workspace and AWS values are text, including IDs, actor names and check details.
  const doc = document.implementation.createHTMLDocument('S3-003 · Recovery report')
  doc.documentElement.lang = 'en'
  doc.head.innerHTML = `<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
    <title>S3-003 · Recovery report</title><style>${style}</style>`
  function add(tag: string, text = '', parent: HTMLElement = doc.body) {
    const el = doc.createElement(tag)
    el.textContent = text
    parent.append(el)
    return el
  }
  function table(title: string, labels: string[], data: (string | number)[][]) {
    add('h2', title)
    const table = add('table')
    const header = add('tr', '', add('thead', '', table))
    for (const label of labels) add('th', label, header).setAttribute('scope', 'col')
    const body = add('tbody', '', table)
    for (const values of data) {
      const tr = add('tr', '', body)
      values.forEach((value, i) => {
        const cell = add('td', String(value), tr)
        cell.setAttribute('data-label', labels[i])
        if (labels[i] === 'Result') cell.className = value === 'Pass' ? 'pass' : 'diff'
      })
    }
    return body
  }
  const utc = (value?: string) => (value ? value.slice(0, 19).replace('T', ' ') + ' UTC' : 'Not recorded')
  const header = add('header')
  add('p', 'BlueDamLab · S3-003 · ' + mode.toUpperCase() + ' · Attempt ' + attempt, header)
  add('h1', 'The Last Approved Register', header)
  if (grade) {
    const result = add('p', '', header)
    add('strong', grade.score + ' / 100', result)
    result.append(
      ' · ' + (grade.passed ? 'Recovery verified' : 'Checks outstanding') + ' · ' + utc(grade.checked),
    )
    if (history.length > 1) add('p', 'Score history · ' + scoreLine(history), header)
    if (s.partialHistory) add('p', historyWarning, header)
  } else add('p', 'No final grade', header)
  if (cleanup) {
    add('h2', 'Training bucket removed')
    add('p', [cleanup.bucket, cleanup.region, utc(cleanup.ended)].filter(Boolean).join(' · '))
    if (cleanup.versions !== undefined)
      add(
        'p',
        'Final cleanup · ' + cleanup.versions + ' object versions · ' + cleanup.markers + ' delete markers',
      )
  } else if (mode === 'aws') add('p', 'Grade only. This report does not confirm bucket removal.')
  if (grade) {
    const selection = grade.evidence
    if (selection)
      add(
        'p',
        'Selected event · ' +
          (selection.event || 'None') +
          ' / Recovery source · ' +
          (selection.choice || 'None'),
      )
    table(
      'Grading checks',
      ['Check', 'Result', 'Points', 'Finding'],
      grade.checks.map((c) => [c.name, c.passed ? 'Pass' : 'Review', c.points + '/' + c.max, c.detail]),
    )
    add(
      'p',
      'At grading · ' +
        grade.versions +
        ' register versions · ' +
        grade.markers +
        ' delete markers · Current ID ' +
        (grade.current || 'Missing'),
    )
    if (grade.inventory) {
      const inv = grade.inventory
      add(
        'p',
        inv.intact.length +
          '/' +
          versions.length +
          ' originals intact · ' +
          (inv.statusIntact ? 'status.json unchanged' : 'Check status.json') +
          ' · Versioning ' +
          (inv.versioning ? 'on' : 'off'),
      )
    }
  }
  if (history.length)
    table(
      'Check history',
      ['Check', 'Time', 'Score'],
      history.map((h, i) => [h.number === null ? 'Unknown' : h.number ?? i + 1, utc(h.checked), h.score + '/100']),
    )
  const timeline = rows.map((row) => [row.time, row.id, row.actor, row.key + ' · ' + row.ref, row.note])
  timeline.splice(approvalIndex, 0, [
    approval,
    'RC-204',
    'Records lead',
    'Signed receipt',
    'Approved for dispatch',
  ])
  table('Incident timeline · 18 Nov 2026 UTC', ['Time', 'Event', 'Actor', 'Record', 'Changes'], timeline)
  const comparison = table(
    'Register comparison',
    ['Record', ...fields],
    [
      ['Receipt · ' + signed, ...fields.map((k) => receipt[k])],
      ...versions.map((v) => [v.ref, ...fields.map((k) => v.content[k])]),
    ],
  )
  versions.forEach((v, i) => {
    fields.forEach((k, j) => {
      if (v.content[k] !== receipt[k]) {
        const cell = comparison.children[i + 1].children[j + 1]
        cell.className = 'diff'
        cell.append(' ≠')
      }
    })
  })
  add('p', '≠ indicates a value that differs from the signed receipt.')
  if (grade?.inventory)
    table(
      'Versions at grading',
      ['Record', 'Matches', 'Saved', 'Version ID'],
      grade.inventory.timeline.map((v) => [
        v.original || 'Recovery',
        v.matches || 'Unknown',
        utc(v.modified || undefined),
        v.id,
      ]),
    )
  add('h2', 'Review before resuming dispatch')
  add(
    'p',
    'Compare the dock, quantity and seal against the signed receipt. Keep the original versions and confirm an ordinary read returns the approved register. Review write access after approval.',
  )
  return '<!doctype html>\n' + doc.documentElement.outerHTML
}

export function reportBytes(s: Session, format: Format) {
  const body = format === 'html' ? htmlReport(s) : JSON.stringify(snapshot(s), null, 2)
  return new TextEncoder().encode(body)
}
