import { ArrowDown } from 'lucide-react'

type Item = { name: string; points: number; max: number }
type Result = { score: number; passed: boolean } & ({ categories: Item[] } | { checks: Item[] })

// The step navigator focuses main after each transition. Describe the result
// there once, without a competing live announcement for every score row.
export function stepLabel(incident: string, step: string, graded: boolean) {
  return {
    'aria-label': incident + ' · ' + step,
    'aria-describedby': graded ? 'grade-summary' : undefined,
  }
}

const missed = (item: Item) => item.points < item.max

export function reviewItem(item: Item, description?: string, stale = false) {
  return {
    role: 'group',
    'aria-label': item.name + ', ' + item.points + ' of ' + item.max + ' points',
    'aria-describedby': description,
    tabIndex: !stale && missed(item) ? 0 : undefined,
    'data-review-item': !stale && missed(item) ? '' : undefined,
  }
}

type Props = { report: Result; aws?: boolean; stale?: boolean }

export function GradeReview({ report, aws, stale }: Props) {
  const categories = 'categories' in report
  const items = categories ? report.categories : report.checks
  const count = items.filter(missed).length
  const unit = categories ? (count === 1 ? 'category' : 'categories') : count === 1 ? 'check' : 'checks'
  const score = (aws ? 'AWS' : 'Local') + ' score ' + report.score + ' out of 100.'
  const summary = stale
    ? 'Earlier ' + score + ' Bucket changed. Recheck needed.'
    : report.passed
      ? score + ' Passed.'
      : count
        ? score + ' ' + count + ' ' + unit + (count === 1 ? ' needs review.' : ' need review.')
        : score + ' Review the result.'

  function review() {
    const first = document.querySelector<HTMLElement>('#main [data-review-item]')
    first?.focus({ preventScroll: true })
    first?.scrollIntoView({ block: 'center' })
  }

  return (
    <>
      <span id="grade-summary" hidden>{summary}</span>
      {!stale && count > 0 && (
        <button className="review-missed no-print" onClick={review}>
          <ArrowDown aria-hidden="true" />
          Review {count} {unit}
        </button>
      )}
    </>
  )
}
