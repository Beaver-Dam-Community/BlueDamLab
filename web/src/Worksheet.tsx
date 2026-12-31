import type { Attempts } from './CheckHistory'

export type Worksheet = {
  baseline: number
  current: number
  score: number
  columns: string[]
  rows: string[][]
}

export type Prediction = { scenario: keyof Attempts; sheet: Worksheet; choice: number | null }

export const questions = {
  's3-003': {
    caption: 'What dispatch read after each copy',
    prompt: 'Both copies have the wrong dock. What else differs from the receipt in B?',
    choices: ['Crate count', 'Seal', 'Nothing else'],
    answer: 1,
    reason: 'Only B changes the seal from NL-3017 to NL-3034. Both copies leave dispatch at West instead of East.',
  },
  'iam-001': {
    caption: 'Policies that grant the register write',
    prompt: 'Which policy still lets the release operator update the register after B?',
    choices: ['access-desk', 'shift-handover', 'Neither policy'],
    answer: 0,
    reason: 'The access-desk policy still grants the write to both roles. Only the access owner needs it.',
  },
  'trail-001': {
    caption: 'Required object writes in the delivery log',
    prompt: 'Whose write was recorded in A but goes missing in B?',
    choices: ['Reviewer', 'Neither writer', 'Intake'],
    answer: 2,
    reason: 'Intake writes to claims/north/ in both batches. B covers the reviewer’s signed file and misses the intake folder.',
  },
  'kms-001': {
    caption: 'Restore requests under two grant plans',
    prompt: 'Plan B closes the manifest. Which required read also stops working?',
    choices: ['Full restore', 'Incremental restore', 'Neither restore'],
    answer: 1,
    reason: 'Plan B requires exactly two context pairs. An incremental backup includes Part as a third pair. Both plans open the full backup.',
  },
}

export function EvidenceTable({ scenario, sheet }: Pick<Prediction, 'scenario' | 'sheet'>) {
  const question = questions[scenario]
  return (
    <table className={scenario === 's3-003' ? undefined : 'worksheet-wide'}>
      <caption>{question.caption} <span>Both scored {sheet.score}/100</span></caption>
      <thead>
        <tr>{sheet.columns.map(label => <th scope="col" key={label}>{label}</th>)}</tr>
      </thead>
      <tbody>
        {sheet.rows.map(([label, ...values]) => (
          <tr key={label}>
            <th scope="row">{label}</th>
            {values.map((value, i) => (
              <td key={i}>
                <span aria-hidden="true">{sheet.columns[i + 1]}</span>
                <bdi>{value}</bdi>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function WorksheetQuestion({ sheet, scenario, choice, choose }: Prediction & {
  choose: (index: number) => void
}) {
  const question = questions[scenario]
  return (
    <div className="worksheet-question">
      <EvidenceTable scenario={scenario} sheet={sheet} />
      <fieldset>
        <legend>{question.prompt}</legend>
        <div className="choices">
          {question.choices.map((label, i) => (
            <label key={label}>
              <input type="radio" name="prediction" checked={choice === i} onChange={() => choose(i)} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <p>Optional prediction · Your choice stays in this tab and does not affect the grade.</p>
    </div>
  )
}

export function WorksheetAnswer({ scenario, sheet, choice }: Prediction) {
  const question = questions[scenario]
  return (
    <>
      <div className="worksheet-paper">
        <EvidenceTable scenario={scenario} sheet={sheet} />
        <p>{question.prompt}</p>
      </div>
      <p className="worksheet-answer">
        <strong>
          {choice === null ? 'What to notice' : choice === question.answer ? 'Correct prediction' : 'Check the evidence'}
        </strong>{' '}
        {question.reason}
      </p>
    </>
  )
}
