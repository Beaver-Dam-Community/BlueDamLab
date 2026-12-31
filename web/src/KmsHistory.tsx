import { useState } from 'react'
import type { Grade, KeyShift } from './kmsModel'
import { historyWarning, scoreLine } from './scoreHistory'

const pageSize = 5

export function KmsHistory({ shift, report }: { shift: KeyShift; report: Grade }) {
  const [start, move] = useState(0)
  const { history, partialHistory } = shift
  const count = history.length
  const end = Math.min(count, start + pageSize)
  const paged = count > pageSize
  const visible = history.slice(count - end, count - start).reverse()
  return (
    <>
      <p>Grade history · {paged && `Latest ${pageSize} of ${count} available · `}{scoreLine(history.slice(-pageSize))}</p>
      {partialHistory && <p>{historyWarning}</p>}
      {count > 1 && (
        <details className="km-history no-print">
          <summary>Review missed checks by revision</summary>
          <div className="row">
            <small role="status">Newest first{paged && ` · ${start + 1}–${end} of ${count} available`}</small>
            {paged && <div className="group">
              <button className="link" aria-disabled={start === 0}
                onClick={() => start > 0 && move(start - pageSize)}>Newer</button>
              <button className="link" aria-disabled={end === count}
                onClick={() => end < count && move(end)}>Older</button>
            </div>}
          </div>
          <ol aria-label="Available checks">
            {visible.map((row, i) => {
              // A partial history keeps its original ordinal or explicitly marks it unknown.
              const number = row.number === undefined ? count - start - i : row.number
              const missed = report.checks.filter((_, j) => row.points[j] === 0).map(check => check.name)
              return (
                <li key={row.revision}>
                  <div><b>{number && `Check ${number} · `}Revision {row.revision}</b>
                    <small>{row.checked.slice(0, 19).replace('T', ' ')} UTC</small>
                  </div>
                  <b>{row.score}/100</b>
                  <span>{missed.length ? 'Missed · ' + missed.join(' · ') : 'All eight checks passed.'}</span>
                </li>
              )
            })}
          </ol>
        </details>
      )}
    </>
  )
}
