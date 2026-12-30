import { useEffect, useState } from 'react'
import { ArrowUpRight, Check, Clock3, Cloud, Copy, Download, Upload } from 'lucide-react'
import { changedSinceGrade, RecoveryReview, versionsLink } from './RecoveryReview'
import type { Act, Confirm, Session } from './Recovery'

type Controls = { s: Session; act: Act; ask: Confirm }
const restorer = 'CDL-S3003-Restorer'

function Setup({ s, act, ask }: Controls) {
  return (
    <div className="rr-setup">
      <div>
        <h2>
          <Clock3 /> Start the 15-minute setup
        </h2>
        <p>Let S3 enable versioning while you investigate. Each new bucket takes at least 15 minutes.</p>
        <small>Private bucket · {s.env.region} · Charges may apply until you end the lab.</small>
      </div>
      {s.verifiedAccount ? (
        <div role="status">
          <b>Account {s.verifiedAccount}</b>
          <small>
            Operator and reader verified. Check your account and region before creating the bucket.
          </small>
          <div className="group">
            <button className="primary" onClick={() => ask('deploy', 'confirm:' + s.verifiedAccount)}>
              Start S3 lab
            </button>
            <button className="link" onClick={() => act('preflight')}>
              Check again
            </button>
          </div>
        </div>
      ) : (
        <div>
          <button className="primary" onClick={() => act('preflight')}>
            Check AWS access
          </button>
          <small>This check creates no resources.</small>
        </div>
      )}
    </div>
  )
}

export function useSetupSeconds(until?: number) {
  const [now, tick] = useState(Date.now())
  const seconds = Math.max(0, Math.ceil((until || 0) - now / 1000))
  const running = seconds > 0
  useEffect(() => {
    if (!running) return
    const update = () => tick(Date.now())
    update()
    const id = setInterval(update, 1000)
    document.addEventListener('visibilitychange', update)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', update)
    }
  }, [running, until])
  return seconds
}

export function SetupTimer({ until, act, seconds }: { until: number; act?: Act; seconds: number }) {
  const running = seconds > 0
  return (
    <div className="rr-timer">
      <div>
        <b role="status">{running ? 'S3 versioning in progress' : 'Versioning wait complete'}</b>
        <small>
          {running
            ? 'Review the evidence now. Prepare the files here after ' +
              new Date(until * 1000).toLocaleTimeString([], { timeZoneName: 'short' }) +
              '.'
            : 'Prepare the original versions to unlock the S3 bucket link.'}
        </small>
      </div>
      {(running || act) && (
        <button className="primary" disabled={running} onClick={() => act?.('seed', 'confirm')}>
          {running ? (
            <>
              <Clock3 /> Versioning setup · {Math.floor(seconds / 60)}m {seconds % 60}s
            </>
          ) : (
            'Prepare training records'
          )}
        </button>
      )}
    </div>
  )
}

function VersionRow({ version, selected }: { version: Session['versions'][number]; selected: boolean }) {
  const [message, setMessage] = useState('')
  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => setMessage(''), 4000)
    return () => clearTimeout(timer)
  }, [message])
  async function copy() {
    try {
      await navigator.clipboard.writeText(version.version)
      setMessage('Copied')
    } catch {
      setMessage('Select the full ID and copy it manually.')
    }
  }
  return (
    <div className={selected ? 'rr-id rr-selected' : 'rr-id'}>
      <b>{version.ref}</b>
      <div>
        {selected && <small>Your selected source</small>}
        <code>{version.version}</code>
      </div>
      <button className="link" aria-label={'Copy version ID for ' + version.ref} onClick={copy}>
        {message === 'Copied' ? <Check /> : <Copy />}
        <span role="status">{message === 'Copied' ? 'Copied' : 'Copy ID'}</span>
      </button>
      {message && message !== 'Copied' && <small role="status">{message}</small>}
    </div>
  )
}

type SavePicker = (options: { suggestedName: string }) => Promise<FileSystemFileHandle>

function SaveRegister({ file, expected }: { file: File; expected: Uint8Array }) {
  const [message, setMessage] = useState('')
  const [saving, setSaving] = useState(false)
  async function save() {
    setSaving(true)
    setMessage('')
    try {
      const picker = (window as Window & { showSaveFilePicker?: SavePicker }).showSaveFilePicker
      if (!picker) {
        const a = document.createElement('a')
        a.href = URL.createObjectURL(file)
        a.download = 'register.json'
        a.click()
        setTimeout(() => URL.revokeObjectURL(a.href), 1500)
        setMessage(
          'Copy requested. Check Downloads. If the browser adds a suffix, move the copy to an empty folder and rename it to register.json.',
        )
        return
      }
      const handle = await picker.call(window, { suggestedName: 'register.json' })
      if (handle.name !== 'register.json' || (await handle.getFile()).size !== 0) {
        setMessage('Choose an empty folder and keep the suggested name. No file contents were written.')
        return
      }
      const stream = await handle.createWritable()
      try {
        await stream.write(file)
        await stream.close()
      } catch (error) {
        await stream.abort().catch(() => {})
        throw error
      }
      const bytes = new Uint8Array(await (await handle.getFile()).arrayBuffer())
      if (bytes.length !== expected.length || !expected.every((b, i) => bytes[i] === b)) {
        setMessage('The saved copy differs from your selection. Do not upload it. Check the file again.')
        return
      }
      setMessage('Saved and verified register.json. Add this copy in the AWS console.')
    } catch (error) {
      setMessage(
        error instanceof DOMException && error.name === 'AbortError'
          ? 'Save canceled. Your original download is unchanged.'
          : 'Could not verify a saved copy. Move the original to an empty folder, rename it to register.json and check again.',
      )
    } finally {
      setSaving(false)
    }
  }
  return (
    <div className="rr-save-copy">
      <button className="secondary" disabled={saving} onClick={save}>
        <Download />
        Save as register.json
      </button>
      <small role="status">
        {message || 'Choose an empty folder. Keep the original download until you verify the copy.'}
      </small>
    </div>
  )
}

function FileCheck({ s }: { s: Session }) {
  const [file, select] = useState<File>()
  const [started, mark] = useState<number>()
  const [result, show] = useState<{ ok: boolean; text: string; copy?: Uint8Array }>()
  const source = s.versions.find((v) => v.ref === s.choice)
  useEffect(() => {
    if (!file || !source) return
    // The fixture is an indented JSON document with one trailing LF.
    const { release, dock, crates, seal } = source.content
    const expected = new TextEncoder().encode(JSON.stringify({ release, dock, crates, seal }, null, 2) + '\n')
    const mismatch = {
      ok: false,
      text: 'Contents differ from ' + source.ref + '. Download that exact version again without editing it.',
    }
    if (/\.(part|tmp|crdownload)$/i.test(file.name)) {
      show({ ok: false, text: 'Wait for the download to finish, then select the completed JSON file.' })
      return
    }
    if (file.size !== expected.length) {
      show(mismatch)
      return
    }
    let active = true
    file
      .arrayBuffer()
      .then((buffer) => {
        if (!active) return
        const bytes = new Uint8Array(buffer)
        if (!expected.every((b, i) => bytes[i] === b)) return show(mismatch)
        if (file.name !== 'register.json') {
          return show({
            ok: false,
            copy: expected,
            text: 'Expected register.json. The bytes match ' + source.ref + '. No new download needed.',
          })
        }
        show({
          ok: true,
          text:
            'Name and contents match your selection (' +
            source.ref +
            '). Now add this file in the AWS console.',
        })
      })
      .catch(() => {
        if (active) show({ ok: false, text: 'Could not read the file. Select the download again.' })
      })
    return () => {
      active = false
    }
  }, [file, source])
  return (
    <div className="rr-precheck">
      <b>Check your download before upload</b> · Optional
      {source && (
        <small>
          Expected for {source.ref} · register.json ·{' '}
          {new TextEncoder().encode(JSON.stringify(source.content, null, 2) + '\n').length} bytes
        </small>
      )}
      <small>Checked only in this browser. This does not upload a file or change your grade.</small>
      {!file &&
        (started ? (
          <small role="status">
            Download marked at {new Date(started).toLocaleTimeString()}. Waiting for your file check. Only the
            browser can show transfer progress.
          </small>
        ) : (
          <button className="link" disabled={!source} onClick={() => mark(Date.now())}>
            I requested the S3 download
          </button>
        ))}
      <label className="secondary">
        Choose file to check
        <input
          type="file"
          disabled={!source}
          aria-label="Check downloaded register"
          onChange={(e) => {
            show(undefined)
            select(e.target.files?.[0])
            e.target.value = ''
          }}
        />
      </label>
      <div role="status">
        {file && <code>{file.name}</code>}
        {result && <small className={result.ok ? 'good' : result.copy ? '' : 'bad'}>{result.text}</small>}
        {!source && <small>Select a source in Evidence to enable this check.</small>}
      </div>
      {result?.copy && file && <SaveRegister file={file} expected={result.copy} />}
    </div>
  )
}

export function ResumeGuide({
  s,
  act,
  guide,
  dismiss,
}: Pick<Controls, 's' | 'act'> & { guide: () => void; dismiss: () => void }) {
  const ready = s.env.phase === 'ready'
  return (
    <section className="rr-resume" aria-label="Resume this attempt">
      <div className="row">
        <b>
          Resume attempt {s.attempt} · {s.env.region}
        </b>
        <button className="link" onClick={dismiss}>
          Dismiss
        </button>
      </div>
      <code>{s.env.bucket}</code>
      <small>
        Saved event · {s.event || 'None'} / Source · {s.choice || 'None'} / Last score ·{' '}
        {s.history.at(-1)?.score ?? 'No checks'}
      </small>
      <div className="rr-access">
        <div>
          <b>Lab server</b>
          <small>
            Renew the training login on the server if needed. The default command is{' '}
            <code>aws login --profile cdl-login</code>.
          </small>
          {s.verifiedAccount && (
            <small className="good" role="status">
              Operator and reader verified · {s.verifiedAccount}
            </small>
          )}
          <button className="link" onClick={() => act('preflight')}>
            Recheck server access
          </button>
        </div>
        <div>
          <b>AWS console</b>
          <small>
            Check the console separately. Sign in as the training user, then switch to <code>{restorer}</code>
            .
          </small>
          <button className="link" onClick={guide}>
            Go to role instructions
          </button>
        </div>
      </div>
      {ready ? (
        <div className="row">
          <small>Already tried uploading? Inspect the current version before uploading again.</small>
          <button className="secondary" onClick={() => act('refresh', '', 2)}>
            Inspect existing upload
          </button>
        </div>
      ) : (
        <small>Continue the versioning wait. This attempt already has a bucket.</small>
      )}
    </section>
  )
}

function RoleGuide({ s, waiting = false }: { s: Session; waiting?: boolean }) {
  const { account, region, phase } = s.env
  if (!account) return null
  const roleUrl = 'https://signin.aws.amazon.com/switchrole?account=' + account + '&roleName=' + restorer
  return (
    <>
      <div className="row">
        <h3>Check your console role</h3>
      </div>
      <p>
        Already using <code>{restorer}</code> in account <code>{account}</code>? Skip the switch. If AWS lists
        several sessions, choose the account above <code>{restorer}/…</code>.
      </p>
      <div className="row">
        <b>Role missing or session expired?</b>
        <a className="secondary" target="_blank" rel="noreferrer" href={roleUrl}>
          Switch role <ArrowUpRight />
        </a>
      </div>
      <p>
        Under <b>Switch from</b>, choose your IAM login (default <code>CDL-IAM001-Login</code>). Never select
        root. If your login has expired, sign in again as the training user, then switch roles.
      </p>
      <details>
        <summary>Resume after a session expires</summary>
        <p>
          Keep this lab open. Use Switch role above. Confirm the role on Console Home, then return here.
          Reopen the bucket from this guide to get a fresh session list. If you already tried an upload, use{' '}
          <b>Refresh AWS state</b> before trying again. Your saved evidence stays in this attempt.
        </p>
        <small>
          The lab cannot see your AWS console session. The setup timer tracks bucket versioning only.
        </small>
      </details>
      <p>
        Check for <code>{restorer}</code> on Console Home. Confirm {region} when you open S3. The{' '}
        <b>Cost and usage</b> (<span lang="ko">비용 및 사용량</span>) widget may show Access denied. Skip that
        widget. This exercise needs no billing access. Check any S3 error separately.
      </p>
      <small>
        {phase === 'warming'
          ? waiting
            ? 'Return here when the timer finishes. Check the role again before opening S3.'
            : 'Your role may have expired during setup. Check the AWS header, then choose Prepare training records below.'
          : 'Once the role matches, continue to step 2.'}
      </small>
    </>
  )
}

function RestoreGuide({ s }: { s: Session }) {
  const { region, bucket } = s.env
  return (
    <ol className="rr-guide">
      <li>
        <RoleGuide s={s} />
      </li>
      <li>
        <div className="row">
          <h3>Return here to open the bucket</h3>
          <a className="secondary" target="_blank" rel="noreferrer" href={versionsLink(s)}>
            Open S3 versions <ArrowUpRight />
          </a>
        </div>
        <p>
          Console Home may open in another region. If the Restorer session is missing after the wait, switch
          again in step 1 and reopen this link.
        </p>
        <div className="rr-target">
          <small>Check the AWS header and bucket name</small>
          <b>
            {restorer} · {region}
          </b>
          <code>{bucket}</code>
        </div>
      </li>
      <li>
        <h3>Match the full version ID</h3>
        <p>
          In <b>Objects</b>, turn on <b>Show versions</b> (<span lang="ko">객체 → 버전 표시</span>) if needed.
          Use the ID to find
          <code> register.json</code>. Several versions can have the same time and size.
        </p>
        {!s.choice && <p className="bad">Choose a source in Evidence before downloading.</p>}
        <div className="rr-ids">
          {s.versions.map((v) => (
            <VersionRow key={v.version} version={v} selected={s.choice === v.ref} />
          ))}
        </div>
      </li>
      <li>
        <h3>
          <Download /> Download one version
        </h3>
        <p>
          Select only the matching row. Choose <b>Download</b> (<span lang="ko">다운로드</span>) once. Save to
          an empty folder. Even a small file may take two minutes or longer to appear.
        </p>
        <p>
          <b>Before retrying</b> open your browser’s downloads (Ctrl+J on Windows). Wait for any pending
          transfer to finish. Ignore temporary files. If a copy already exists, check it below.
        </p>
        <details>
          <summary>Download did not start?</summary>
          <p>
            If there is no pending or completed download, choose <b>Actions → Download as</b> (
            <span lang="ko">작업 → 다운로드 형식</span>). Right-click the file link and choose{' '}
            <b>Save link as</b> (<span lang="ko">다른 이름으로 링크 저장</span>). Keep the name{' '}
            <code>register.json</code>.
          </p>
        </details>
        <FileCheck key={s.choice} s={s} />
      </li>
      <li>
        <h3>
          <Upload /> Upload as the current version
        </h3>
        <p>
          At the same bucket root, choose <b>Upload → Add files</b> (<span lang="ko">업로드 → 파일 추가</span>
          ). Select the unchanged download. Check for exactly one file named <code>register.json</code>.
          Remove any suffix like
          <code> (1)</code> from the local filename first.
        </p>
        <small>
          Keep all earlier versions and leave <code>status.json</code> untouched.
        </small>
        <p>
          Choose <b>Upload</b> (<span lang="ko">업로드</span>). Wait for one successful file and zero failures
          (<span lang="ko">성공 1건, 실패 0건</span>), then return here to verify the upload.
        </p>
        <small>
          A settings error under Destination details (<span lang="ko">대상 세부 정보</span>) is separate from
          the file result. If the upload failed, stay on the result page and read the file error.
        </small>
        <details>
          <summary>Seeing a permissions error?</summary>
          <p>
            Check the role and bucket above. For settings warnings, reload the console before selecting a
            file. Ask the administrator to check <code>GetBucketOwnershipControls</code>,{' '}
            <code>GetEncryptionConfiguration</code>, <code>GetBucketDefaultStorageClass</code> and, for Object
            Lock (<span lang="ko">객체 잠금</span>), <code>GetBucketObjectLockConfiguration</code> on the
            training bucket. Leave permissions and encryption unchanged.
          </p>
        </details>
      </li>
    </ol>
  )
}

export function ConsoleRecovery({ s, act, ask, seconds = 0 }: Controls & { seconds?: number }) {
  const e = s.env
  return (
    <section className="card pad rr-console">
      {e.phase !== 'idle' && (
        <h2>
          <Cloud /> AWS console · {e.region}
        </h2>
      )}
      {e.message && (
        <p className="bad" role="alert">
          {e.message}
        </p>
      )}
      {e.phase === 'idle' && <Setup s={s} act={act} ask={ask} />}
      {e.phase === 'warming' && (
        <>
          <SetupTimer until={e.readyAt!} seconds={seconds} />
          <div className="rr-guide rr-prepare">
            <RoleGuide s={s} waiting={seconds > 0} />
          </div>
        </>
      )}
      {e.phase === 'ready' && <RestoreGuide s={s} />}
      {e.phase === 'ready' && <RecoveryReview s={s} act={act} />}
      <EndLab s={s} ask={ask} />
    </section>
  )
}

export function EndLab({ s, ask }: Pick<Controls, 's' | 'ask'>) {
  const e = s.env
  if (s.mode !== 'aws' || e.phase === 'idle') return null
  return (
    <>
      {['attention', 'warming', 'ready'].includes(e.phase) && (
        <div className="row rr-end">
          <div>
            {s.report?.passed && !changedSinceGrade(s) && e.phase === 'ready' && (
              <b>End the lab to save your grade and cleanup details together.</b>
            )}
            <code>{e.bucket}</code>
            <small>
              This bucket is still active. End the lab to remove its training files and stop storage charges.
            </small>
          </div>
          <button className="secondary" onClick={() => ask('end')}>
            End S3 lab
          </button>
        </div>
      )}
      {e.phase === 'deleted' && (
        <section role="status" className="rr-closed">
          <b>
            <Check /> Training bucket removed
          </b>
          <code>{e.bucket}</code>
          <small>
            {e.region}{' '}
            {e.ended && '· ' + new Date(e.ended).toISOString().slice(0, 19).replace('T', ' ') + ' UTC'}
          </small>
          {e.cleanup && (
            <span>
              Removed in the final cleanup · {e.cleanup.versions} object versions · {e.cleanup.markers} delete
              markers
            </span>
          )}
          <small>
            {s.report
              ? 'Your grade and cleanup details remain available in the final report.'
              : 'No final grade. The report includes cleanup details.'}
          </small>
        </section>
      )}
    </>
  )
}
