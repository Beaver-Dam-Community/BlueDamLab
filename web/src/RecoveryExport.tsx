import { useEffect, useState } from 'react'
import { scopedKey } from './visitStorage'
import { Download, FileText } from 'lucide-react'
import type { Session } from './Recovery'
import { reportBytes, reportName, type Format } from './recoveryReport'

type Transfer = { name: string; format: Format; requested: number; failed?: boolean }
export type Export = (s: Session, format: Format, retry?: boolean) => void
const storageKey = (s: Session) => scopedKey('s3-003/export/' + reportName(s, 'json'))

export function useReportExport(s?: Session) {
  const [transfer, setTransfer] = useState<Transfer>()
  const key = s && storageKey(s)
  useEffect(() => {
    if (!key) return
    try {
      const item = JSON.parse(sessionStorage.getItem(key) || 'null')
      if (item && ['html', 'json'].includes(item.format) && Number.isFinite(item.requested)) setTransfer(item)
    } catch {
      /* The status is still available in memory. */
    }
  }, [key])
  const start: Export = (session, format, retry = false) => {
    const name = reportName(session, format)
    const status = document.querySelector('.rr-export-status')
    if (!retry && transfer?.name === name && !transfer.failed && status) {
      status.scrollIntoView({ block: 'center' })
      return
    }
    const next: Transfer = { name, format, requested: Date.now() }
    try {
      const blob = new Blob([reportBytes(session, format)], {
        type: format === 'html' ? 'text/html;charset=utf-8' : 'application/json',
      })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = name
      setTimeout(() => URL.revokeObjectURL(link.href), 1500)
      link.click()
      try {
        sessionStorage.setItem(storageKey(session), JSON.stringify(next))
      } catch {}
    } catch {
      next.failed = true
    }
    setTransfer(next)
    requestAnimationFrame(() =>
      document.querySelector('.rr-export-status')?.scrollIntoView({ block: 'center' }),
    )
  }
  const current = s && transfer && transfer.name === reportName(s, transfer.format) ? transfer : undefined
  return { start, current }
}

export function ReportDownload({
  s,
  start,
  primary = false,
}: {
  s: Session
  start: Export
  primary?: boolean
}) {
  return (
    <div className="rr-export group">
      <button className={primary ? 'primary' : 'secondary'} onClick={() => start(s, 'json')}>
        <Download />
        {s.env.phase === 'ready' && s.report?.passed ? 'Download grade only' : 'Download report'}
      </button>
      <button className="secondary" onClick={() => start(s, 'html')}>
        <FileText />
        Download HTML
      </button>
    </div>
  )
}

export function ExportStatus({ s, transfer, start }: { s: Session; transfer: Transfer; start: Export }) {
  const [file, select] = useState<File>()
  const [verified, verify] = useState<boolean>()
  const [delayed, delay] = useState(false)
  const { format, name, requested, failed } = transfer
  useEffect(() => {
    const timer = setTimeout(() => delay(true), Math.max(0, requested + 120000 - Date.now()))
    return () => clearTimeout(timer)
  }, [requested])
  useEffect(() => {
    if (!file) return
    let active = true
    const expected = reportBytes(s, format)
    if (file.size !== expected.length || /\.(tmp|crdownload|part)$/i.test(file.name)) {
      verify(false)
      return
    }
    file
      .arrayBuffer()
      .then((buffer) => {
        const bytes = new Uint8Array(buffer)
        if (active) verify(expected.every((b, i) => b === bytes[i]))
      })
      .catch(() => {
        if (active) verify(false)
      })
    return () => {
      active = false
    }
  }, [file, s, format])
  return (
    <section className="rr-export-status rr-precheck" aria-label="Report download">
      <div role="status">
        <b>
          {verified ? 'Saved report verified' : failed ? 'Download could not start' : 'Download requested'} ·{' '}
          {new Date(requested).toLocaleTimeString()}
          <code>{name}</code>
        </b>
        {verified && <small className="good">{file?.name} matches this report byte for byte.</small>}
        {verified === false && (
          <small className="bad">
            Could not verify this copy. Select the completed {format.toUpperCase()} report for this attempt.
          </small>
        )}
      </div>
      {!verified && (
        <>
          <small>
            {delayed && 'More than two minutes have passed. '}Check Downloads (Ctrl+J on Windows) before
            retrying. The lab cannot see browser transfers. Select the finished file to verify it locally.
          </small>
          <div className="group">
            <label className="secondary">
              Verify saved report
              <input
                type="file"
                aria-label="Verify saved report"
                accept={'.' + format}
                onChange={(e) => {
                  verify(undefined)
                  select(e.target.files?.[0])
                  e.target.value = ''
                }}
              />
            </label>
          </div>
        </>
      )}
      <button className="link" onClick={() => start(s, format, true)}>
        {verified ? 'Save another' : 'Retry'} {format.toUpperCase()} download
      </button>
    </section>
  )
}
