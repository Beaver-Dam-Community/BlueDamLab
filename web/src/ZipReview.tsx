import type { ReactNode } from 'react'
import type { Pair } from './ReportPair'
import { GradeEvidence, type Evidence } from './SingleReview'

type Grade = { revision: number; score: number; passed: boolean }
export type DemoReview = {
  status: 'bundle'
  total: number
  incidents: {
    scenario: string
    attempt: number
    checks: Grade[]
    comparison?: Pair
    lastChange?: Pair
    latest: Evidence
    restartLimit: string | null
  }[]
}

type Result = { status: 'verified' } & Omit<DemoReview, 'status'>
type Disputed = { status: 'mismatch'; mismatches: { file: string; differences: string[] }[] }

export async function replayZip(file: File, workspace: string): Promise<DemoReview | string> {
  if (!file.size || file.size > 8 * 1024 * 1024) return 'Choose the original demo ZIP up to 8 MiB.'
  const response = await fetch('/api/review', {
    method: 'POST',
    headers: { 'Content-Type': 'application/zip', 'X-Lab-Workspace': workspace },
    body: file,
    redirect: 'error',
  })
  const result: Result | Disputed | { error: string } = await response.json()
  if ('error' in result) return result.error
  if (!response.ok) throw new Error()
  if (result.status === 'mismatch') {
    const [first, ...more] = result.mismatches
    return 'Saved grade differs from replay in ' + first.file + ' (' + first.differences.join(', ') + '). ' +
      (more.length ? 'Check ' + more.length + ' more disputed ' + (more.length === 1 ? 'report. ' : 'reports. ') : '') +
      'Check the original download and grader version before comparing repairs.'
  }
  if (result.status !== 'verified' || !result.incidents.length) throw new Error()
  return { ...result, status: 'bundle' }
}

export function ZipReview({ result, explain }: { result: DemoReview; explain: (pair: Pair) => ReactNode }) {
  const limit = result.incidents.find(incident => incident.restartLimit)?.restartLimit
  return (
    <section className="pair-result zip-review" tabIndex={-1} aria-label="Demo ZIP review">
      <h1 className="pair-print-title">BlueDamLab · Demo ZIP review</h1>
      <h2>{result.total === 1 ? 'One saved grade matches' : result.total + ' saved grades match'} local replay</h2>
      <p>Scores run from first to latest. Each verdict describes the latest check in the ZIP.</p>
      {result.incidents.map(({ scenario, attempt, checks, comparison, lastChange, latest: evidence }) => {
        const latest = checks[checks.length - 1]
        const previous = checks.at(-2)
        const delta = latest.score - (previous?.score ?? latest.score)
        return (
          <div className="zip-incident" key={scenario}>
            <div className="pair-verdict">
              <strong>{scenario.toUpperCase()} · Attempt {attempt}</strong>
              <strong className={latest.passed ? 'good' : 'bad'}>{latest.passed ? 'Passed' : 'Needs work'}</strong>
            </div>
            <ol aria-label={scenario.toUpperCase() + ' scores'}>
              {checks.map(check => (
                <li key={check.revision}>Revision {check.revision} <b>{check.score}/100</b></li>
              ))}
            </ol>
            {lastChange && previous && (
              <p className="zip-delta">
                Latest change · Revisions {previous.revision} → {latest.revision} ·{' '}
                <strong className={delta < 0 ? 'bad' : delta > 0 ? 'good' : ''}>
                  {delta === 0 ? 'Same total' : (delta > 0 ? '+' : '') + delta + ' points'}
                </strong>
                {previous.passed && !latest.passed && ' · The previous repair passed.'}
              </p>
            )}
            <details className="no-print single-review">
              <summary>Explain {scenario.toUpperCase()} revision {latest.revision}</summary>
              <GradeEvidence result={evidence} />
            </details>
            {lastChange && (
              <details className="no-print">
                <summary>Compare last two {scenario.toUpperCase()} repairs</summary>
                {explain(lastChange)}
              </details>
            )}
            {comparison && (
              <details className="no-print">
                <summary>Compare first and latest {scenario.toUpperCase()} repairs</summary>
                {explain(comparison)}
              </details>
            )}
          </div>
        )
      })}
      {limit ? <p className="no-print">{limit}</p> : (
        <details className="no-print single-review">
          <summary>Try another repair from this ZIP</summary>
          In the BlueDamLab folder, run this command with the path to your ZIP.
          <code>python lab.py demo --from-report "demo-reports.zip"</code>
          Each incident starts from its latest graded answers. Keep this ZIP for earlier checks.
        </details>
      )}
      <small>This review leaves your workspace unchanged. It cannot confirm authorship or AWS state.</small>
    </section>
  )
}
