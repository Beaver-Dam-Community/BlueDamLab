import type { GradeSnapshot } from './model'
import { fromBundle, isBaseline, isWorksheet } from './visitStorage'

export function ReopenedReport({ scenario, state }: {
  scenario: string
  state: GradeSnapshot
}) {
  if (!isBaseline(scenario, state)) return null
  if (fromBundle) {
    return (
      <p className="notice reopened-report no-print">
        Latest check from your ZIP · {state.report?.score}/100. Recheck your edits to compare.
        Earlier checks stay in the original ZIP.
      </p>
    )
  }
  if (isWorksheet) {
    const review = scenario === 's3-003' ? 'Review recovery' : scenario === 'iam-001' ? 'Review policy'
      : scenario === 'kms-001' ? 'Review grants' : 'Review selectors'
    return (
      <p className="notice reopened-report no-print">
        Worksheet · Repair B scored {state.report?.score}/100. Choose {review} to try your own fix.
      </p>
    )
  }
  return (
    <p className="notice reopened-report no-print">
      Reopened from a local report at {state.report?.score}/100. Recheck your edits to compare. Your file stays unchanged.
    </p>
  )
}
