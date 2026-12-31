export type Review = {
  status: 'reviewed'
  saved?: { attempt: number; revision: number; checked: string }
  scenario: string
  score: number
  passed: boolean
  comparison: { matches: boolean; differences: string[] }
  checks: { name: string; points: number; max: number; detail: string }[]
  observations: string[]
  restartLimit: string | null
}

export type Evidence = Pick<Review, 'checks' | 'observations'>

export function GradeEvidence({ result }: { result: Evidence }) {
  const { checks, observations } = result
  const first = checks.find(row => row.points < row.max)
  return (
    <>
      <ul>{observations.map((item, i) => <li key={i}>{item}</li>)}</ul>
      {first && <p>Review first · <b>{first.name}</b></p>}
      <dl>
        {checks.map(row => (
          <div key={row.name}>
            <dt>{row.name}</dt>
            <dd className={row.points === row.max ? 'good' : 'bad'}>{row.points}/{row.max} points</dd>
            {row.detail && <dd>{row.detail}</dd>}
          </div>
        ))}
      </dl>
    </>
  )
}

export function SingleReview({ result }: { result: Review }) {
  const { comparison, restartLimit } = result
  return (
    <section tabIndex={-1} className="pair-result single-review" aria-label="Report review">
      <h1 className="pair-print-title">BlueDamLab · Local report review</h1>
      <div className="pair-verdict">
        <strong>{result.scenario.toUpperCase()}</strong>
        <strong className={comparison.matches ? '' : 'bad'}>
          {comparison.matches ? 'Saved grade matches replay' : 'Saved grade differs from replay'}
        </strong>
      </div>
      {result.saved && (
        <p className="pair-revisions">
          Workspace history · Attempt {result.saved.attempt} · Revision {result.saved.revision}
          {' · '}{result.saved.checked.slice(0, 19).replace('T', ' ')} UTC
        </p>
      )}
      {!comparison.matches && (
        <p className="review-dispute">
          Different fields · {comparison.differences.join(', ')}. Check the original file and grader version.
          The score below comes from a fresh replay of the submitted answers.
        </p>
      )}
      <div className="pair-title">
        <span>Replayed score · {result.score}/100</span>
        <b className={result.passed ? 'good' : 'bad'}>{result.passed ? 'Passed' : 'Needs work'}</b>
      </div>
      <GradeEvidence result={result} />
      {comparison.matches && (restartLimit ? <p>{restartLimit}</p> : (
        <details className="no-print">
          <summary>Try another repair</summary>
          {result.saved
            ? 'Choose Download replay copy for this revision. Replace report.json with the saved filename.'
            : 'Start a temporary demo. Replace report.json with the file you chose.'}
          <code>python lab.py demo --from-report "report.json"</code>
        </details>
      ))}
      <small>Replay checks the submitted answers and grade. It cannot confirm authorship, file identity or AWS state.</small>
    </section>
  )
}
