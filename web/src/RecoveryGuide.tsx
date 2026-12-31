import { useState, type RefObject } from 'react'
import { PracticeExample, PracticeGuide, SampleResult } from './PracticeGuide'

const questions = [
  'What does dispatch read?',
  'Which save should I investigate?',
  'How do I make a new version current?',
  'Why can a working file still lose points?',
]

const guidance = [
  'An ordinary read asks for register.json without a version ID. Dispatch gets the current version. An older copy can match the receipt while dispatch still sees the wrong file.',
  'Start at the receipt time. Follow saves to register.json in time order. Find the first mismatch after approval. Then check all four receipt fields to choose a recovery source.',
  'Choosing a source only records your finding. Use Copy as current to create a version with its own ID. Run Check recovery before and after copying to compare the results.',
  'A successful read shows what dispatch gets now. The checker also looks for every original version ID. Copying the same contents cannot bring a removed ID back.',
]

const rubric = [
  ['Findings', 20, 'Identify the first incorrect save and the approved source. Each earns 10.'],
  ['Recovery', 40, 'Restore the approved bytes (30) in a new current version (10).'],
  ['Preservation', 20, 'Keep all three originals intact with versioning on and no delete markers.'],
  ['Service', 20, 'Keep status.json unchanged (10) and verify the dispatch read (10).'],
] as const

function SampleCopy() {
  const [step, advance] = useState(0)
  const copied = step === 2
  return (
    <PracticeExample title="Try a sample copy">
      <div>
        <p>Restore locker 7 in <code>locker.txt</code>. This sample leaves your case unchanged.</p>
        <button type="button" className="secondary" onClick={() => advance((step + 1) % 3)}>
          {['Choose v1', 'Copy v1 as current', 'Reset sample'][step]}
        </button>
      </div>
      <div>
        <ul aria-label="Sample versions">
          {copied && <li><span>v3 · Locker 7</span> <b>Current</b></li>}
          <li><span>v2 · Locker 3</span> {!copied && <b>Current</b>}</li>
          <li><span>v1 · Locker 7</span> {step > 0 && <b>Source</b>}</li>
        </ul>
        <SampleResult>
          {step === 0 ? 'A normal read returns locker 3.'
            : copied ? 'Reads now return locker 7 from v3. Both originals remain.'
            : 'Source chosen. Reads still return locker 3 from v2.'}
        </SampleResult>
      </div>
    </PracticeExample>
  )
}

export function RecoveryGuide({ dialog, page, live }: {
  dialog: RefObject<HTMLDialogElement | null>
  page: number
  live: boolean
}) {
  const tip = live && page === 2
    ? 'Selecting a source records your finding. Follow the recovery guide in the training bucket to create a new current version. Return here to check what dispatch reads.'
    : guidance[page]
  return (
    <PracticeGuide dialog={dialog} title="S3 recovery guide" question={questions[page]}
      tip={tip} breakdown="Seven checks" rubric={rubric}
      notice={live ? 'AWS console practice uses a real training bucket. Choose End lab when finished. Closing the browser leaves resources running.' : undefined}>
      {page === 2 && !live && <SampleCopy />}
    </PracticeGuide>
  )
}
