import { useState, type RefObject } from 'react'
import { PracticeExample, PracticeGuide, SampleResult } from './PracticeGuide'
import { Guidance, useDesk } from './Workbench'

const hints = [
  [
    'What should each desk be able to do?',
    'Start with the duty roster. Keep each required read and write working, even if a quiet shift has no example of that duty in the event log.',
  ],
  [
    'Which request needs a closer look?',
    'Compare the actor and operation with the roster. A successful response tells you a request worked. The roster tells you whether it was part of that desk’s job.',
  ],
  [
    'Which records support my finding?',
    'Follow each policy attached to the desk at the time of the request. Find every one that allowed the operation. Cite the changes that established those grants.',
  ],
  [
    'Why might an extra permission remain?',
    'In this exercise, two policies can allow the same operation. Check all grants and the duties that still depend on them before changing the policy.',
  ],
  [
    'How do I check both sides of the repair?',
    'Look for both blocked writes and all four working duties. A lower score after a change can mean that a legitimate task stopped working.',
  ],
] as const

const rubric = [
  ['Diagnosis', 20, 'Identify the request, trace its original grants and cite the supporting records.'],
  ['Containment', 35, 'Block each desk from doing the other desk’s write.'],
  ['Service continuity', 25, 'Preserve both reads and each desk’s own write.'],
  ['Policy hygiene', 10, 'Keep the two writes in separate policies, including detached policies.'],
  ['Prevention', 10, 'Choose a check that catches missing duties and extra permissions.'],
] as const

function SampleGrants() {
  const [packing, setPacking] = useState(true)
  const [relief, setRelief] = useState(true)
  return (
    <PracticeExample title="Try two sample grants">
      <div>
        <p>Stop a sample desk from printing labels. Each attached policy allows printing. This leaves your case unchanged.</p>
      </div>
      <div>
        <label>
          Packing policy
          <input type="checkbox" checked={packing} onChange={e => setPacking(e.target.checked)} />
        </label>
        <label>
          Relief policy
          <input type="checkbox" checked={relief} onChange={e => setRelief(e.target.checked)} />
        </label>
        <SampleResult>
          {packing && relief ? '2 grants. Printing allowed.'
            : packing || relief ? '1 grant. ' + (packing ? 'Packing' : 'Relief') + ' still allows printing.'
            : 'No grants. Printing blocked.'}
        </SampleResult>
      </div>
    </PracticeExample>
  )
}

export function IamGuide({ dialog, page, mode }: {
  dialog: RefObject<HTMLDialogElement | null>
  page: number
  mode: 'local' | 'verify' | 'console'
}) {
  const { visit } = useDesk()
  const easy = visit.support === 'Easy'
  const [question, tip] = easy ? hints[page] : [
    visit.support + ' investigation',
    'Use the duty roster and records to document your finding, repair the permissions and check your work.',
  ]
  const notice = mode === 'console'
    ? 'AWS console practice uses real resources. Edit only the supplied policies. Check your changes and end the lab to remove resources. Closing this window leaves the stack running.'
    : mode === 'verify' ? 'Only a confirmed AWS check deploys real, billable resources.' : undefined
  return (
    <PracticeGuide dialog={dialog} title="IAM practice guide" question={question}
      tip={tip} breakdown="Five categories" rubric={rubric} notice={notice}>
      {easy && page === 3 && mode === 'local' && <SampleGrants />}
      <Guidance />
    </PracticeGuide>
  )
}
