import { useState, type RefObject } from 'react'
import { PracticeExample, PracticeGuide, SampleResult } from './PracticeGuide'

const hints = [
  [
    'Which operations need a record?',
    'A successful operation can still be missing from the review log. In this exercise a management event describes a trail change. Data events describe reads and writes to objects. Check the approved folder before deciding which object events belong here.',
  ],
  [
    'Which omission needs attention?',
    'Choose Skipped and read the receipts in time order. Compare each bucket and folder with the request. For the first required gap, check the operation and path against the original selector. A skipped event alone cannot prove a delivery failure.',
  ],
  [
    'What does the prefix match?',
    'The selector compares characters from the beginning of the object ARN. A slash can separate a folder from a similar name. Use “Changes only” to inspect the original receipts. “Check coverage” tests fresh operations.',
  ],
  [
    'What does this check prove?',
    'Match new requests by actor and operation. Look for a required event that went missing or an unrelated event that appeared. Even a perfect check only proves coverage for this exercise. Keep the original receipts to document earlier gaps.',
  ],
] as const

const rubric = [
  ['Diagnosis', 20, 'Identify the first required gap (10) and explain its cause (10).'],
  ['Coverage', 40, 'Keep trail changes (10), production reads (15) and production writes (15).'],
  ['Boundaries', 20, 'Exclude the neighboring archive (10) and the sandbox bucket (10).'],
  ['Future keys', 20, 'Cover the full approved folder, including subfolders absent from the receipts.'],
] as const

const keys = ['ready/east/a.csv', 'ready/west/b.csv', 'ready-old/c.csv']

function PrefixExample() {
  const [prefix, choose] = useState('ready')
  const count = keys.filter(key => key.startsWith(prefix)).length
  return (
    <PracticeExample title="Try a sample prefix">
      <div>
        <p>Match only <code>ready/</code> and its files. This sample leaves your draft unchanged.</p>
        <label>
          Sample key prefix
          <select value={prefix} onChange={event => choose(event.target.value)}>
            {['ready', 'ready/', 'ready/east/'].map(item => <option key={item}>{item}</option>)}
          </select>
        </label>
      </div>
      <div>
        <ul aria-label="Sample files">
          {keys.map(key => {
            const match = key.startsWith(prefix)
            return (
              <li key={key}>
                <code>{match ? <><mark>{prefix}</mark>{key.slice(prefix.length)}</> : key}</code>
                <b>{match ? 'Included' : 'Skipped'}</b>
              </li>
            )
          })}
        </ul>
        <SampleResult>
          {count + ' of 3 included. ' + (count === 3 ? 'The neighbor starts with the same letters.'
            : count === 1 ? 'This misses the west folder.' : 'The slash excludes the neighbor.')}
        </SampleResult>
      </div>
    </PracticeExample>
  )
}

export function TrailGuide({ dialog, page }: { dialog: RefObject<HTMLDialogElement | null>; page: number }) {
  const [question, tip] = hints[page]
  return (
    <PracticeGuide dialog={dialog} title="Audit practice guide" question={question}
      tip={tip} breakdown="Eight checks" rubric={rubric}>
      {page === 2 && <PrefixExample />}
    </PracticeGuide>
  )
}
