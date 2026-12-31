const contents = {
  evidence: 'Start at the briefing with the same receipts and no answers.',
  draft: 'Continue with these answers and no grades.',
  report: 'Keep this check as a baseline and try the next batch.',
}

type Props = { kind: keyof typeof contents; filename: string }

// Only offer a command for a name produced by the lab. Browsers cannot
// supply the final destination or tell us if the user renamed the file.
export function KmsFileHelp({ kind, filename }: Props) {
  return (
    <div className="km-file-help no-print">
      <b>{contents[kind]}</b>
      <p>In the BlueDamLab folder, run this command for a temporary demo. Put the full path to your download inside the quotes.</p>
      <code>python lab.py demo --from-{kind} "{filename}"</code>
    </div>
  )
}
