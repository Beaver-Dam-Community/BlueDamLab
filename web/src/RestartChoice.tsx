import { workspaceId } from './model'
import { isDemo, isWorksheet } from './visitStorage'

export function restartNotice() {
  if (isWorksheet) return 'Save the ZIP from All incidents first. Restarting leaves this incident’s worksheet pair out of the next download.'
  if (isDemo) return 'Download your report first. This demo only shows checks from the current attempt.'
  if (!workspaceId) return 'Download your report first. Your other incidents are unaffected.'
  return 'Find earlier checks in Workspace history. Your other incidents stay unchanged.'
}

type Incident = 'iam' | 's3' | 'trail' | 'kms'
const startingPoint = {
  iam: 'Keep the same events and duty roster. Reset findings, notes and permissions.',
  s3: 'Keep the same receipt and start again with the three original versions.',
  kms: 'Keep the same desk and receipts. Reset the grants and start at batch 1.',
  trail: 'Keep the same audit gap and receipts. Reset the selectors and start at batch 1.',
}

export function RestartChoice({ incident, repeat, choose }: {
  incident: Incident
  repeat: boolean
  choose: (same: boolean) => void
}) {
  if (!workspaceId) return null
  return (
    <fieldset className="restart-choice">
      <legend>Next attempt</legend>
      <label>
        <input type="radio" name="shift" checked={!repeat} onChange={() => choose(false)} />
        <span><b>New shift</b><small>Practice with a new set of records.</small></span>
      </label>
      <label>
        <input type="radio" name="shift" checked={repeat} onChange={() => choose(true)} />
        <span><b>Repeat this shift</b><small>{startingPoint[incident]}</small></span>
      </label>
    </fieldset>
  )
}
