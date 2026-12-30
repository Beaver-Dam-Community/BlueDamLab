import { useRef, useState } from 'react'

// Check size before reading the selected file. This runs entirely in the browser.
export async function compareReport(file: File, expected: Uint8Array) {
  if (/\.(tmp|crdownload|part|partial|download)$/i.test(file.name)) return 'incomplete'
  if (file.size !== expected.length) return 'different'
  try {
    const bytes = new Uint8Array(await file.arrayBuffer())
    return bytes.length === expected.length && expected.every((b, i) => b === bytes[i])
      ? 'match'
      : 'different'
  } catch {
    return 'unreadable'
  }
}

const messages = {
  incomplete: 'Wait for the download to finish, then choose the completed JSON report.',
  different: 'This file does not match the current grade. Choose the original JSON from this check.',
  unreadable: 'Could not read the selected file. Choose the completed download.',
  match: 'Saved report verified. The file matches this report byte for byte.',
}

export function VerifyReport({ snapshot }: { snapshot: object }) {
  const body = JSON.stringify(snapshot, null, 2)
  // Reset the selected file and pending comparison when a live result changes.
  return <JsonComparison key={body} body={body} />
}

function JsonComparison({ body }: { body: string }) {
  const [message, update] = useState('')
  const check = useRef(0)
  async function verify(file?: File) {
    const id = ++check.current
    if (!file) return update('')
    update('Checking file…')
    const result = await compareReport(file, new TextEncoder().encode(body))
    if (id === check.current) update(messages[result])
  }
  return (
    <details className="verify-report no-print">
      <summary>Verify a downloaded report</summary>
      <p>Choose the JSON report from this check. Your browser compares it locally without uploading it.</p>
      <input
        type="file"
        aria-label="Verify saved report"
        accept=".json,application/json"
        onChange={(e) => verify(e.currentTarget.files?.[0])}
      />
      <small role="status">{message}</small>
    </details>
  )
}
