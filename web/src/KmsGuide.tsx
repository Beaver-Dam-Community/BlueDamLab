import { useState, type RefObject } from 'react'
import { PracticeExample, PracticeGuide, SampleResult } from './PracticeGuide'

const hints = [
  [
    'What does the key protect?',
    'Restore opens backups using Decrypt. Writer seals the next backup using Encrypt. Check both jobs. A solution that turns everything off leaves the team unable to recover.',
  ],
  [
    'Which read needs an explanation?',
    'Filter by Opened. Compare each workload, Desk and Kind with the request in time order. Then look for an active grant for the same actor and operation. A failed retry is different from a successful read.',
  ],
  [
    'Can two grants allow one job?',
    'One matching grant is enough. Narrowing one path has no effect on a second permission. Compare full and incremental backups and check which labels are stable across both.',
  ],
  [
    'What does a fresh batch prove?',
    'Compare the expected and actual outcome for each job. Look for both an extra read and an approved job that now fails. The receipt IDs, other desk and part number can change without changing the requirement.',
  ],
] as const

const rubric = [
  ['Evidence', 20, 'Identify the first unexpected read (10) and the original grant behind it (10).'],
  ['Restore', 30, 'Open the full backup (15) and a new incremental part (15).'],
  ['Scope', 30, 'Deny another desk’s backup (15) and the same desk’s manifest (15).'],
  ['Workloads', 20, 'Block the retired Exporter (10) and preserve the next write (10).'],
] as const

function Sample() {
  const [exact, choose] = useState(false)
  const [extra, toggle] = useState(true)
  const [missing, omit] = useState(false)
  const mismatch = extra && missing
  const denied = exact && extra && !missing
  return (
    <PracticeExample title="Try a sample context">
      <p>A sample grant requires <code>Team=Maps</code>. The stored copy may have an extra label. This example has no effect on your plan.</p>
      <label><input type="checkbox" checked={exact} onChange={e => choose(e.target.checked)} />Use Equals instead of Subset</label>
      <label><input type="checkbox" checked={extra} onChange={e => toggle(e.target.checked)} />Store an extra Tile=7 pair</label>
      <label><input type="checkbox" disabled={!extra} checked={mismatch} onChange={e => omit(e.target.checked)} />Omit Tile from the request</label>
      <p>Stored · Team=Maps{extra ? ' · Tile=7' : ''}<br />Requested · Team=Maps{extra && !missing ? ' · Tile=7' : ''}</p>
      <SampleResult>
        {mismatch ? 'Context mismatch. The grant matches, but the request left out a stored pair.'
          : denied ? 'Denied. Equals rejects a request with an extra pair.'
          : 'Opened. The grant matches and the request repeats every stored pair.'}
      </SampleResult>
    </PracticeExample>
  )
}

export function KmsGuide({ dialog, page }: { dialog: RefObject<HTMLDialogElement | null>; page: number }) {
  const [question, tip] = hints[page]
  return (
    <PracticeGuide dialog={dialog} title="Backup key practice guide" question={question} tip={tip}
      breakdown="Eight checks" rubric={rubric}>
      {(page === 1 || page === 2) && <Sample key={page} />}
    </PracticeGuide>
  )
}
