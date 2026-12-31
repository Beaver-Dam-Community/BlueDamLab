import { expect, type Page } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { readFile } from 'node:fs/promises'

// Serve saved practice, a report or a worksheet on a fresh loopback port. Closing stdin
// also releases the temporary workspace on platforms without POSIX signals.
const runLab = `
import sys, tempfile, threading
from pathlib import Path
from incident.reopen import open_draft, open_evidence, open_snapshot
from incident.kms import Kms
from incident.server import make_server
with tempfile.TemporaryDirectory(prefix="BlueDamLab replay ") as folder:
    root = Path(folder)
    practice = sys.argv[1] == "practice"
    case = open_snapshot(root, Path(sys.argv[2])) if sys.argv[1] == "report" else None
    if sys.argv[1] == "kms-case":
        Kms(root, demo=True, first_batch=(int(sys.argv[2]), 1))
    draft = sys.argv[1] == "draft"
    if draft:
        open_draft(root, Path(sys.argv[2]))
    if sys.argv[1] == "evidence":
        open_evidence(root, Path(sys.argv[2]))
    if practice and sys.argv[2:] == ["single"]:
        from incident.recovery import Recovery
        from incident.store import Workspace
        from incident.trail import Trail
        iam = Workspace(root, demo=True)
        iam.update("validate", iam.state())
        Recovery(root, demo=True).action(dict(action="grade", attempt=1, revision=0, value=""))
        for batch in (Trail(root, demo=True), Kms(root, demo=True)):
            batch.action(dict(action="grade", attempt=1, revision=0, draft=batch.state()["draft"]))
    elif practice:
        from incident.worksheet import prepare_worksheet
        prepare_worksheet(root)
        if sys.argv[2:] == ["previous-verification"]:
            import sqlite3
            from contextlib import closing
            from incident.store import Workspace
            with closing(sqlite3.connect(Workspace(root).db)) as db, db:
                db.execute("""INSERT INTO aws_check (attempt,revision,phase,stack,region)
                              VALUES (1,2,'complete','private-stack','private-region')""")
        if sys.argv[2:] == ["disputed"]:
            # Simulate interrupted grade records in these disposable attempts.
            import json, sqlite3
            from contextlib import closing
            from incident.recovery import Recovery
            from incident.store import Workspace
            from incident.trail import Trail
            with closing(sqlite3.connect(Workspace(root).db)) as db, db:
                db.execute("UPDATE validation SET report='{}' WHERE revision=2")
            for store, table in ((Recovery(root), "runs"), (Trail(root), "shifts"), (Kms(root), "shifts")):
                with closing(sqlite3.connect(store.db)) as db, db:
                    state = store._read(db)
                    state["report"]["score"] = 0
                    db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
    with make_server(root, demo=not practice, reopened=case, kms_draft=draft,
                     worksheet=sys.argv[1] == "worksheet") as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        route = case if isinstance(case, str) else ""
        if draft or sys.argv[1] in ("evidence", "kms-case"):
            route = "kms-001"
        print(f"http://127.0.0.1:{server.server_port}/{route}", flush=True)
        try:
            sys.stdin.buffer.read(1)
        finally:
            server.shutdown()
            thread.join()
`

export async function withTemporaryLab(
  parent: Page,
  mode: { report: string } | { evidence: string } | { draft: string } | { kmsCase: number } | { worksheet: true } | { demo: true } | { practice: true; disputed?: boolean; previousVerification?: boolean; single?: boolean },
  run: (page: Page, origin: string, pathname: string) => Promise<void>,
) {
  const page = await parent.context().newPage()
  const args = 'report' in mode ? ['report', mode.report]
    : 'evidence' in mode ? ['evidence', mode.evidence]
    : 'draft' in mode ? ['draft', mode.draft]
    : 'kmsCase' in mode ? ['kms-case', String(mode.kmsCase)]
    : ['practice' in mode ? 'practice' : 'worksheet' in mode ? 'worksheet' : 'demo']
  if ('practice' in mode && mode.single) args.push('single')
  if ('practice' in mode && mode.disputed) args.push('disputed')
  if ('practice' in mode && mode.previousVerification) args.push('previous-verification')
  const process = spawn('python', ['-E', '-S', '-B', '-c', runLab, ...args], {
    cwd: '..', windowsHide: true, stdio: ['pipe', 'pipe', 'inherit'],
  })
  const closed = once(process, 'exit')
  try {
    let url = ''
    for await (const chunk of process.stdout.iterator({ destroyOnReturn: false })) {
      url += chunk.toString()
      if (url.includes('\n')) break
    }
    const { origin, pathname } = new URL(url.trim())
    await page.route('**/*', r => new URL(r.request().url()).origin === origin ? r.continue() : r.abort())
    await run(page, origin, pathname)
  } finally {
    process.stdin.end()
    await page.close()
    expect((await closed)[0]).toBe(0)
  }
}

export async function retryDownload(parent: Page, path: string) {
  const original = await readFile(path)
  const { scenario, report } = JSON.parse(original.toString('utf8'))
  await withTemporaryLab(parent, { report: path }, async (page, origin, pathname) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    expect(pathname).toBe('/' + scenario)
    await page.setViewportSize({ width: 320, height: 650 })
    await page.goto(origin + pathname)
    const view = page.getByRole('main')
    await expect(view).toHaveAccessibleName(/Debrief/)
    await expect(page.locator('.reopened-report')).toContainText(report.score + '/100')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
    await page.setViewportSize({ width: 1280, height: 720 })
    await button('Briefing').click()
    await page.reload()
    await expect(view).toHaveAccessibleName(/Briefing/)
    await button('Debrief ' + report.score).click()

    if (scenario === 's3-003') {
      await button('Review recovery').click()
      await button('Copy local-r01 as current').click()
      await button('Check recovery').click()
    } else if (scenario === 'iam-001') {
      await button('Review policy').click()
      await page.getByRole('checkbox', { name: 'Release operator / access-desk' }).uncheck()
      await button('Validate changes').click()
    } else if (scenario === 'kms-001') {
      await button('Review grants').click()
      await page.getByRole('radio', { name: /Subset/ }).check()
      await button('Check grants').click()
    } else {
      expect(scenario).toBe('trail-001')
      await button('Review selectors').click()
      const prefix = page.getByRole('textbox', { name: 'Object ARN starts with' })
      await prefix.fill(await prefix.inputValue() + '/')
      await button('Check coverage').click()
    }
    await expect(view).toHaveAccessibleDescription('Local score 100 out of 100. Passed.')
    await expect(page.locator('.reopened-report')).toHaveCount(0)
    await page.getByRole('link', { name: 'All incidents' }).click()
    await button('Compare saved reports').click()
    await button('Workspace history').click()
    await page.getByRole('combobox', { name: 'Incident', exact: true }).selectOption(scenario)
    await button('Compare grades').click()
    await expect(page.locator('.pair-result')).toContainText('+' + (100 - report.score) + ' points')

    const api = scenario === 's3-003' ? 'recovery' : scenario === 'iam-001' ? 'incident' : scenario === 'kms-001' ? 'kms' : 'trail'
    const read = async () => (await page.request.get(origin + '/api/' + api)).json()
    const before = await read()
    await page.goto(origin + pathname)
    await button('Restart lab').click()
    const repeat = page.getByRole('radio', { name: /Repeat this shift/ })
    await repeat.check()
    await button('Cancel').click()
    await button('Restart lab').click()
    await expect(page.getByRole('radio', { name: /New shift/ })).toBeChecked()
    await page.setViewportSize({ width: 320, height: 580 })
    await repeat.check()
    const confirm = button('Start new attempt')
    await expect(confirm).toBeInViewport({ ratio: 1 })
    const done = page.waitForResponse(response => response.request().method() === 'POST' &&
      response.request().postDataJSON()?.sameShift === true)
    await confirm.click()
    expect((await done).ok()).toBe(true)
    await expect(view).toHaveAccessibleName(/Briefing/)
    await page.reload()
    await expect(view).toHaveAccessibleName(/Briefing/)
    await expect(page.locator('.reopened-report')).toHaveCount(0)
    const next = await read()
    expect(next.state ?? next).toMatchObject({ attempt: 2, revision: 0, report: null, history: [] })
    if (api === 'recovery') {
      expect(next.receipt).toEqual(before.receipt)
      expect(next.replay).toMatchObject({ seed: before.replay.seed, copies: [], removed: [], event: '', choice: '' })
    } else if (api === 'incident') {
      expect(next.case).toEqual(before.case)
      expect(next.state.draft).toMatchObject({ event: '', sources: [], citations: [], policy: next.case.original })
    } else {
      expect(next.baseline).toEqual(before.baseline)
      expect(next.draft).toEqual({ ...next.starter, event: '', [api === 'kms' ? 'grant' : 'cause']: '' })
      expect(next.batch).toBeUndefined()
    }
  })
  expect((await readFile(path)).equals(original)).toBe(true)
}
