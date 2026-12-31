export type ScoreRecord = {
  revision?: number
  score: number
  checked: string
  // Only partial histories carry an ordinal. Null means the original count is unknown.
  number?: number | null
}

export const historyWarning = 'Some checks are missing from this view. Comparisons use the last available scores.'

export function scoreLine(history: ScoreRecord[]) {
  return history.map(row => row.number ? '#' + row.number + ' · ' + row.score : row.score).join(' → ')
}

export function lastCheck(history: ScoreRecord[]) {
  const number = history.at(-1)?.number
  return number === undefined ? history.length : number
}
