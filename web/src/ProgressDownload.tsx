import { useEffect, useRef, useState } from 'react'
import { Download } from 'lucide-react'
import type { Attempts } from './CheckHistory'
import { downloadFile } from './downloadJson'
import { pageWorkspace, WorkspaceConflict } from './model'
import { isDemo } from './visitStorage'

type Props = {
  workspace: string
  attempts: Attempts
  refresh: () => void
}

const incidents = ['iam-001', 's3-003', 'trail-001', 'kms-001'] as const

function savedPositions(attempts: Attempts) {
  return Object.fromEntries(incidents.map(id => {
    const row = attempts[id]
    return [id, row ? [row.attempt, row.revision] : null]
  }))
}

function samePositions(attempts: Attempts, positions: Record<string, unknown>) {
  return incidents.every(id => {
    const row = attempts[id]
    const pair = positions[id]
    return row
      ? Array.isArray(pair) && pair.length === 2 && pair[0] === row.attempt && pair[1] === row.revision
      : pair === null
  })
}

function sameGrades(attempts: Attempts, grades: Record<string, unknown>) {
  return incidents.every(id => {
    const row = attempts[id]
    const expected = row?.previousVerification ? 'aws_check' : row?.recheck ? 'recheck_needed' : row?.score ?? null
    return grades[id] === expected
  })
}

export function ProgressDownload({ workspace, attempts, refresh }: Props) {
  const [busy, lock] = useState(false)
  const [error, warn] = useState('')
  const [archive, setArchive] = useState('')
  const current = useRef(attempts)
  current.current = attempts
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])

  function changed() {
    warn('Saved progress changed. Review the refreshed cards and download again.')
    refresh()
  }

  async function save() {
    if (active.current) return
    const { signal } = (active.current = new AbortController())
    lock(true)
    setArchive('')
    warn('')
    try {
      const requested = savedPositions(current.current)
      const response = await fetch(isDemo ? '/api/demo-reports' : '/api/progress', {
        headers: { 'X-Lab-Workspace': workspace, 'Content-Type': 'application/json' },
        method: isDemo ? 'POST' : 'GET',
        body: isDemo ? JSON.stringify(requested) : undefined,
        cache: 'no-store',
        redirect: 'error',
        signal,
      })
      if (signal.aborted) return
      if (pageWorkspace(response) !== workspace)
        throw new WorkspaceConflict('This address now serves another workspace.')
      if (response.status === 409) return changed()
      if (response.status === 400 && isDemo) {
        const message = (await response.json()).error
        if (!signal.aborted && typeof message === 'string') return warn(message)
      }
      if (!response.ok) throw new Error()
      if (isDemo) {
        const zip = await response.blob()
        if (signal.aborted) return
        if (zip.type !== 'application/zip' || !zip.size) throw new Error()
        if (!samePositions(current.current, requested)) return changed()
        const time = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z')
        const name = 'BlueDamLab-demo-reports-' + time + '.zip'
        downloadFile(zip, name)
        setArchive(name)
        return
      }
      const { html, filename, positions, grades } = await response.json()
      if (signal.aborted) return
      if (typeof html !== 'string' || !html.startsWith('<!doctype html>') ||
          !/^bluedamlab-progress-\d{8}T\d{6}Z\.html$/.test(filename) || !positions || !grades) throw new Error()
      // A restore or a failed recheck may change a grade without advancing the revision.
      if (!samePositions(current.current, positions) || !sameGrades(current.current, grades)) return changed()
      downloadFile(new Blob([html], { type: 'text/html;charset=utf-8' }), filename)
    } catch (reason) {
      if (signal.aborted) return
      if (reason instanceof WorkspaceConflict) {
        warn(isDemo ? 'This demo changed. Reopen the original demo.' : 'The local workspace changed. Reopen the original workspace.')
        refresh()
      } else {
        warn('Could not prepare the download. Check the local server and try again.')
      }
    } finally {
      active.current = null
      if (!signal.aborted) lock(false)
    }
  }

  return (
    <div className="progress-download no-print">
      <p id="progress-help">{isDemo
        ? 'Save all graded answers from current attempts. The ZIP excludes drafts, notes and earlier attempts.'
        : 'Save a printable summary of all four incidents. Answers and browser backups stay out.'}</p>
      <button id={isDemo ? 'demo-reports' : undefined} className="secondary" aria-describedby="progress-help" disabled={busy} onClick={save}>
        <Download aria-hidden="true" /> {busy ? 'Checking progress…' : isDemo ? 'Download demo reports' : 'Download progress'}
      </button>
      {error && <p role="alert" className="bad">{error}</p>}
      {archive && (
        <div className="archive-help" role="status">
          <strong>Check your download before closing the demo</strong>
          <p>Open Compare saved reports, choose Downloaded files, select the ZIP in either field and choose Review ZIP.</p>
          <details>
            <summary>Check from a terminal</summary>
            <p>In the BlueDamLab folder, use the full path to the ZIP. Keep the quotes around it.</p>
            <code>python lab.py review "{archive}" --compare</code>
          </details>
          <details>
            <summary>Continue this demo later</summary>
            <p>Use the full path to this ZIP in the BlueDamLab folder. A new demo starts with the latest graded answers for each included incident.</p>
            <code>python lab.py demo --from-report "{archive}"</code>
            <p>Keep the original ZIP for earlier checks. Ungraded edits and notes stay out.</p>
          </details>
        </div>
      )}
    </div>
  )
}
