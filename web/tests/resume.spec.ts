import { expect, test, type Page } from '@playwright/test'
import { spawnSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { withTemporaryLab } from './reopen'

test.use({ baseURL: 'http://127.0.0.1:18776' })

async function deferAndReopen(page: Page, escape = false) {
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  if (escape) await page.keyboard.press('Escape')
  else await dialog.getByRole('button', { name: 'Review later' }).click({ timeout: 3000 })
  await expect(dialog).toBeHidden()
  const review = page.getByRole('button', { name: 'Review interrupted work' })
  await expect(review).toBeFocused({ timeout: 3000 })
  await page.keyboard.press('Enter')
  await expect(dialog).toBeVisible()
  await expect(dialog.getByRole('button', { name: 'Review later' })).toBeFocused()
}

test('Disputed grades open the saved work for inspection before a deliberate recheck', async ({ page: parent }) => {
  await withTemporaryLab(parent, { practice: true, disputed: true }, async (page, origin) => {
    await page.setViewportSize({ width: 320, height: 650 })
    const writes: string[] = []
    page.on('request', request => {
      if (request.method() === 'POST') writes.push(request.postDataJSON().action ?? 'validate')
    })
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const main = page.getByRole('main')
    for (const [id, label, editor, check, action] of [
      ['IAM-001', 'Review saved policy', 'Remediation', 'Validate changes', 'validate'],
      ['S3-003', 'Review saved register', 'Recovery', 'Check recovery', 'grade'],
      ['TRAIL-001', 'Review saved selector', 'Selectors', 'Check coverage', 'grade'],
      ['KMS-001', 'Review saved grants', 'Grants', 'Check grants', 'grade'],
    ]) {
      await page.goto(origin)
      const card = page.getByRole('link', { name: new RegExp(id) })
      await expect(card).toContainText('Recheck needed')
      await card.click()
      await expect(page.getByRole('alert')).toContainText('The saved grade could not be reproduced.')
      await button('Open menu').click()
      await button('Debrief').click()
      await expect(main).not.toContainText('No grade yet')
      await expect(main).not.toContainText('Earlier checks remain')
      await expect(page.locator('[data-review-item]')).toHaveCount(0)
      await button(label).press('Enter')
      await expect(main).toHaveAccessibleName(id + ' · ' + editor)
      await expect(main).toBeFocused()
      await expect(button(label)).toHaveCount(0)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
      expect(writes).toEqual([])
      await button(check).press('Enter')
      await expect(main).toHaveAccessibleDescription(/^Local score \d+ out of 100/)
      await expect(page.getByRole('alert')).toHaveCount(0)
      expect(writes.splice(0)).toEqual([action])
      await page.reload()
      await expect(main).toHaveAccessibleDescription(/^Local score \d+ out of 100/)
    }
  })
})

test('IAM can restore an interrupted edit after the original tab closes', async ({ page, context }) => {
  await page.goto('/iam-001')
  await page.getByRole('button', { name: 'Findings' }).click()
  await page.route('**/api/save', route => route.abort())
  await page.getByRole('combobox').selectOption('EV-003')
  const warning = page.getByRole('alert')
  await expect(warning).toContainText('--port 18776')
  const reload = warning.getByRole('button', { name: 'Reload' })
  await page.route('**/api/incident', route => route.abort(), { times: 1 })
  await reload.click()
  await expect(warning).toContainText('Still disconnected')
  await expect(page.getByRole('combobox')).toHaveValue('EV-003')
  await page.route('**/api/incident', route => route.fulfill({
    headers: { 'X-Lab-Workspace': 'another' }, json: { state: { attempt: 1, revision: 0 } },
  }), { times: 1 })
  await reload.click()
  await expect(warning).toContainText('Different workspace')
  await expect(warning.getByRole('button', { name: 'Download draft' })).toBeEnabled()
  await expect(page.getByRole('combobox')).toHaveValue('EV-003')
  await page.close()
  const next = await context.newPage()
  await next.setViewportSize({ width: 320, height: 620 })
  await next.goto('/')
  const card = next.getByRole('link', { name: /IAM-001/ })
  await expect(card).toContainText('Browser backup')
  await expect(card).toContainText('Review interrupted work')
  await expect(next.getByText('Browser backup', { exact: true })).toHaveCount(1)
  expect(await next.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await card.click()
  await deferAndReopen(next, true)
  await expect(next.getByRole('dialog')).toContainText('unsaved draft')
  expect(await next.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  const preview = next.getByRole('dialog').locator('.backup-preview')
  await preview.getByText('Preview unsaved answers', { exact: false }).press('Enter')
  await expect(preview).toContainText('1 changed')
  await expect(preview).toContainText('Recorded request')
  await expect(preview.locator('dd')).toHaveText(['Empty', 'EV-003'])
  expect(await preview.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  await preview.getByText('Backup JSON').click()
  await expect(preview.locator('pre')).toContainText('EV-003')
  await preview.getByText('Preview unsaved answers', { exact: false }).click()
  const download = next.waitForEvent('download')
  await next.getByRole('button', { name: 'Download backup' }).click()
  const backup = await (await download).path()
  const review = spawnSync('python', ['-E', '-S', '../lab.py', 'review', backup, '--json'], { encoding: 'utf8' })
  expect(review.status, review.stderr).toBe(2)
  const error = JSON.parse(review.stdout)
  expect(error.message).toContain('backup')
  expect(error).not.toHaveProperty('score')
  await next.getByRole('button', { name: 'Restore draft' }).click({ timeout: 4000 })
  await expect(next.getByRole('combobox')).toHaveValue('EV-003')
  await next.reload()
  await expect(next.getByRole('combobox')).toHaveValue('EV-003')
  await expect(next.getByRole('dialog')).toHaveCount(0)
  await next.goto('/')
  await expect(card).toContainText('Resume incident')
  await expect(card).not.toContainText('Browser backup')
})

test('TRAIL never restores over a newer revision and keeps the unsent draft available', async ({ page }) => {
  await page.goto('/trail-001')
  await page.getByRole('button', { name: 'Selectors', exact: true }).click()
  await page.route('**/api/trail', route =>
    route.request().method() === 'POST' ? route.abort() : route.continue())
  await page.getByRole('textbox').fill('interrupted/')
  await expect(page.getByText('Replay unavailable')).toBeVisible()
  await expect(page.getByText('Replay · before → after')).toBeHidden()
  await page.getByRole('button', { name: 'Reload' }).click()
  await expect(page.getByRole('button', { name: 'Restore draft' })).toBeVisible()
  await deferAndReopen(page)
  const saved = await (await page.request.get('/api/trail')).json()
  const other = await page.request.post('/api/trail', {
    headers: { Origin: new URL(page.url()).origin },
    data: { action: 'save', attempt: saved.attempt, revision: saved.revision, draft: { ...saved.draft, prefix: 'newer/' } },
  })
  expect(other.ok()).toBeTruthy()
  await page.unroute('**/api/trail')
  await page.getByRole('button', { name: 'Restore draft' }).click()
  await expect(page.getByRole('dialog')).toContainText('Another tab')
  await page.reload()
  await expect(page.getByRole('button', { name: 'Restore draft' })).toHaveCount(0)
  await page.getByText('Preview unsaved answers', { exact: false }).click()
  const comparison = page.getByRole('dialog').locator('.backup-change')
  await expect(comparison).toContainText('Object ARN starts with')
  await expect(comparison.locator('dd')).toHaveText(['newer/', 'interrupted/'])
  const copy = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download backup' }).click()
  expect(JSON.parse(await readFile(await (await copy).path(), 'utf8')).draft.prefix).toBe('interrupted/')
  await page.getByRole('button', { name: 'Keep saved version' }).click()
  await expect(page.getByRole('textbox')).toHaveValue('newer/')
})

test('S3 recovers one copy, handles a lost grade response and independently replays the JSON', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.goto('/s3-003')
  await button('Recovery').click()
  await page.route('**/api/recovery', route => route.abort(), { times: 1 })
  await button('Copy local-r01 as current').click()
  await button('Reload').click()
  await deferAndReopen(page, true)
  expect((await (await page.request.get('/api/recovery')).json()).replay.copies).toHaveLength(0)
  await button('Retry copy').click({ timeout: 4000 })
  await expect(button('Remove local-copy-1')).toBeVisible()
  await page.route('**/api/recovery', async route => {
    await route.fetch()
    await route.abort()
  }, { times: 1 })
  await button('Check recovery').click()
  await button('Reload').click()
  await button('Review later').click({ timeout: 4000 })
  await page.getByRole('link', { name: 'All incidents' }).click()
  const s3 = page.getByRole('link', { name: /S3-003/ })
  await expect(s3).toContainText('Browser backup')
  await expect(s3).toContainText('Last grade')
  await s3.click()
  await deferAndReopen(page)
  await button('View saved grade').click({ timeout: 4000 })
  const download = page.waitForEvent('download')
  await button('Download report').click()
  const file = await (await download).path()
  const report = JSON.parse(await readFile(file, 'utf8'))
  expect(report.history).toHaveLength(1)
  expect(report.report.versions).toBe(4)
  const replay = spawnSync('python', ['-E', '-S', '../lab.py', 'review', file, '--compare', '--json'], {
    encoding: 'utf8',
  })
  expect(replay.status, replay.stderr).toBe(1)
  const recalculated = JSON.parse(replay.stdout)
  expect(recalculated.comparison).toEqual({ matches: true, differences: [] })
  expect(recalculated.checks).toEqual(report.report.checks)

  await button('Review recovery').click()
  await page.route('**/api/recovery', async route => {
    await route.fetch()
    await route.abort()
  }, { times: 1 })
  await button('Copy local-r01 as current').click()
  await button('Reload').click()
  await expect(page.getByRole('dialog')).toContainText('New version found')
  await expect(page.getByRole('dialog')).toContainText('contents match the requested source')
  await expect(button('Retry copy')).toHaveCount(0)
  await button('Keep saved version').click()
  await expect(button('Remove local-copy-2')).toBeVisible()
  await expect(button('Remove local-copy-3')).toHaveCount(0)
})

test('S3 distinguishes a recorded selection from a different copy saved in another tab', async ({ page }) => {
  await page.goto('/s3-003')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await button('Evidence').click()
  await page.route('**/api/recovery', async route => {
    await route.fetch()
    await route.abort()
  }, { times: 1 })
  await page.getByRole('button', { name: /^r01/ }).click()
  await button('Reload').click()
  await expect(page.getByRole('dialog')).toContainText('Selection saved')
  await expect(button('Retry selection')).toHaveCount(0)
  await button('Keep saved version').click()
  await button('Recovery').click()
  const before = await (await page.request.get('/api/recovery')).json()
  await page.route('**/api/recovery', route => route.abort(), { times: 1 })
  await button('Copy local-r01 as current').click()
  await expect(button('Reload')).toBeVisible()
  const other = await page.request.post('/api/recovery', {
    headers: { Origin: new URL(page.url()).origin },
    data: { action: 'copy', value: 'local-r02', attempt: before.attempt, revision: before.revision },
  })
  expect(other.ok()).toBeTruthy()
  await button('Reload').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Different version found')
  await expect(dialog).toContainText('local-r01')
  await expect(dialog).toContainText('local-r02')
  await expect(button('Retry copy')).toHaveCount(0)
  await button('Keep saved version').click()
  const after = await (await page.request.get('/api/recovery')).json()
  expect(after.replay.copies.length).toBe(before.replay.copies.length + 1)
  expect(after.revision).toBe(before.revision + 1)
})

test('A deferred audit backup stays downloadable after a new local edit', async ({ page }) => {
  await page.goto('/trail-001')
  await page.getByRole('button', { name: 'Selectors', exact: true }).click()
  await page.route('**/api/trail', route => route.abort(), { times: 1 })
  await page.getByRole('textbox').fill('original-backup/')
  await page.getByRole('button', { name: 'Reload' }).click()
  await page.getByRole('button', { name: 'Review later' }).click({ timeout: 3000 })
  const review = page.getByRole('button', { name: 'Review interrupted work' })
  let resume!: () => void
  const wait = new Promise<void>(resolve => { resume = resolve })
  await page.route('**/api/trail', async route => {
    await wait
    await route.continue()
  }, { times: 1 })
  try {
    await page.getByRole('textbox').fill('new-local-answer/')
    await expect(review).toBeDisabled()
  } finally {
    resume()
  }
  await expect(review).toBeEnabled()
  await review.click()
  await expect(page.getByRole('dialog')).toContainText('saved version changed')
  await expect(page.getByRole('button', { name: 'Restore draft' })).toHaveCount(0)
  const copy = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download backup' }).click()
  expect(JSON.parse(await readFile(await (await copy).path(), 'utf8')).draft.prefix).toBe('original-backup/')
  await page.getByRole('button', { name: 'Keep saved version' }).click()
  await expect(review).toHaveCount(0)
  await expect(page.getByRole('textbox')).toHaveValue('new-local-answer/')
})

test('Dashboard scopes an interrupted audit to the workspace, attempt and browser lifetime', async ({ page }) => {
  await page.goto('/trail-001')
  await page.getByRole('button', { name: 'Selectors', exact: true }).click()
  await page.route('**/api/trail', route => route.abort(), { times: 1 })
  await page.getByRole('textbox').fill('pending-private-answer/')
  await page.getByRole('button', { name: 'Reload' }).click()
  await page.getByRole('button', { name: 'Review later' }).click({ timeout: 4000 })
  await page.getByRole('link', { name: 'All incidents' }).click()
  const trail = page.getByRole('link', { name: /TRAIL-001/ })
  await expect(trail).toContainText('Browser backup')
  await expect(trail).not.toContainText('pending-private-answer/')
  const original = await page.request.get('/api/dashboard')
  const data = await original.json()
  const scope = original.headers()['x-lab-workspace']
  for (const [workspace, attempt] of [['other', data.trail.attempt], [scope, data.trail.attempt + 1]]) {
    await page.route('**/api/dashboard', route => route.fulfill({
      headers: { 'X-Lab-Workspace': workspace },
      json: { ...data, trail: { ...data.trail, attempt } },
    }), { times: 1 })
    await page.reload()
    await expect(trail).toBeVisible()
    await expect(trail).not.toContainText('Browser backup')
  }
  await page.reload()
  await expect(trail).toContainText('Review interrupted work')
  await page.clock.install()
  await page.clock.fastForward(8 * 86400000)
  await page.reload()
  await expect(trail).toBeVisible()
  await expect(trail).not.toContainText('Browser backup')
})

test('Server saves still work when browser storage is blocked', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', { get() { throw new Error('Disabled') } })
  })
  await page.goto('/trail-001')
  const edit = page.getByRole('button', { name: 'Selectors', exact: true })
  await edit.click()
  await page.getByRole('textbox').fill('no-storage/')
  await expect(page.locator('.saved')).toHaveText('Saved locally')
  await page.reload()
  await edit.click()
  await expect(page.getByRole('textbox')).toHaveValue('no-storage/')
})

test('An open tab can retry a draft when browser storage is blocked', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', { get() { throw new Error('Disabled') } })
  })
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.goto('/trail-001')
  await button('Selectors').click()
  const prefix = page.getByRole('textbox')
  await page.route('**/api/trail', route => route.abort(), { times: 1 })
  await prefix.fill('retry-without-storage/')
  await expect(page.getByRole('alert')).toContainText('No browser backup')
  const writes: string[] = []
  page.on('request', r => { if (r.method() === 'POST') writes.push(r.url()) })
  await page.setViewportSize({ width: 320, height: 680 })
  await button('Reload').click()
  await expect(button('Retry saving draft')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  expect(writes).toHaveLength(0)
  await button('Retry saving draft').click()
  await expect(page.getByRole('main')).toHaveAccessibleName(/Briefing/)
  await page.setViewportSize({ width: 1440, height: 900 })
  await button('Selectors').click()
  await expect(prefix).toHaveValue('retry-without-storage/')
  expect(writes).toHaveLength(1)
})

test('A lost acknowledgement can reopen matching answers without another write', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', { get() { throw new Error('Disabled') } })
  })
  await page.goto('/trail-001')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await button('Selectors').click()
  const writes: string[] = []
  page.on('request', r => { if (r.method() === 'POST') writes.push(r.url()) })
  await page.route('**/api/trail', async route => {
    const response = await route.fetch()
    expect(response.ok()).toBe(true)
    await route.abort()
  }, { times: 1 })
  await page.getByRole('textbox').fill('response-lost/')
  await expect(page.getByRole('alert')).toContainText('No browser backup')
  await page.route('**/api/trail', async route => {
    const response = await route.fetch()
    const data = await response.json()
    data.draft = Object.fromEntries(Object.entries(data.draft).reverse())
    await route.fulfill({ response, json: data })
  }, { times: 1 })
  await button('Reload').click()
  await expect(button('Open saved answers')).toBeVisible()
  await expect(button('Retry saving draft')).toHaveCount(0)
  await button('Open saved answers').click()
  await expect(page.getByRole('main')).toHaveAccessibleName(/Briefing/)
  await button('Selectors').click()
  await expect(page.getByRole('textbox')).toHaveValue('response-lost/')
  expect(writes).toHaveLength(1)
})

test('A newer save between reconnect and retry keeps the unsent answer available', async ({ page, context }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', { get() { throw new Error('Disabled') } })
  })
  const other = await context.newPage()
  for (const tab of [page, other]) {
    await tab.goto('/iam-001')
    await tab.getByRole('button', { name: 'Findings' }).click()
  }
  const value = page.getByRole('combobox')
  const initial = await value.inputValue()
  const [unsaved, newer] = ['EV-001', 'EV-002', 'EV-003'].filter(id => id !== initial)
  await page.route('**/api/save', route => route.abort(), { times: 1 })
  await value.selectOption(unsaved)
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await button('Reload').click()
  await expect(button('Retry saving draft')).toBeVisible()
  await other.getByRole('combobox').selectOption(newer)
  await expect(other.locator('.saved')).toHaveText('Saved locally')
  await button('Retry saving draft').click()
  await expect(page.getByRole('alert')).toContainText('The saved work changed')
  await expect(button('Retry saving draft')).toHaveCount(0)
  await expect(value).toHaveValue(unsaved)
  const [file] = await Promise.all([page.waitForEvent('download'), button('Download draft').click()])
  expect(JSON.parse(await readFile(await file.path(), 'utf8')).draft.event).toBe(unsaved)
  await button('Reload without saving').click()
  await expect(page.getByRole('main')).toHaveAccessibleName(/Briefing/)
  await button('Findings').click()
  await expect(value).toHaveValue(newer)
})

for (const [incident, step, check, score] of [
  ['iam-001', 'Debrief', 'Validate current draft', '.score'],
  ['s3-003', 'Recovery', 'Check recovery', '.rr-result'],
  ['trail-001', 'Selectors', 'Check coverage', '.ta-score'],
  ['kms-001', 'Grants', 'Check grants', '.km-score'],
]) {
  test(incident + ' retires an open grade when another tab edits the attempt', async ({ page, context }) => {
    const observer = await context.newPage()
    await observer.goto('/' + incident)
    await observer.locator('nav').getByRole('button', { name: step, exact: true }).click()
    await observer.getByRole('button', { name: check, exact: true }).click()
    await expect(observer.locator(score)).toBeVisible()
    await page.goto('/' + incident)
    if (incident === 'iam-001') {
      await page.getByRole('button', { name: 'Findings', exact: true }).click()
      const event = page.getByRole('combobox')
      await event.selectOption((await event.inputValue()) === 'EV-004' ? 'EV-002' : 'EV-004')
    } else if (incident === 's3-003') {
      await page.getByRole('button', { name: 'Recovery', exact: true }).click()
      await page.getByRole('button', { name: 'Copy local-r01 as current' }).click()
    } else if (incident === 'kms-001') {
      await page.getByRole('button', { name: 'Grants', exact: true }).click()
      await page.getByRole('checkbox', { name: /Require Kind/ }).click()
    } else {
      await page.getByRole('button', { name: 'Selectors', exact: true }).click()
      await page.getByRole('textbox').fill('changed-in-another-tab/')
    }
    await expect(page.locator('.saved')).toHaveText('Saved locally')
    await expect(observer.getByRole('alert')).toContainText('This grade is out of date')
    await expect(observer.locator('.saved')).toHaveText('Reload needed')
    await expect(observer.getByRole('button', { name: 'Restart lab' })).toBeDisabled()
    await expect(observer.locator(score)).toBeHidden()
    await expect(observer.getByRole('button', { name: 'Download report' })).toHaveCount(0)
    await observer.getByRole('button', { name: 'Reload saved attempt' }).click()
    await expect(observer.locator('.saved')).toHaveText('Saved locally')
    await expect(observer.locator(score)).toBeHidden()
    await expect(observer.getByRole('alert')).toHaveCount(0)
  })
}

for (const [incident, step, check, path, read, field] of [
  ['iam-001', 'Debrief', 'Validate current draft', 'validate', 'incident', 'guardrail'],
  ['trail-001', 'Selectors', 'Check coverage', 'trail', 'trail', 'prefix'],
  ['kms-001', 'Grants', 'Check grants', 'kms', 'kms', 'writer'],
]) {
  test(incident + ' compares the actual submitted answers after a lost grade response', async ({ page }) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const current = async () => {
      const data = await (await page.request.get('/api/' + read)).json()
      return data.state || data
    }
    await page.goto('/' + incident)
    async function restart() {
      await button('Restart lab').click()
      await button('Start new attempt').click()
      await expect(page.getByRole('dialog')).toBeHidden()
      await expect(page.locator('.saved')).toHaveText('Saved locally')
    }
    await restart()
    const original = await current()
    const url = '**/api/' + path
    const other = incident === 'iam-001'
      ? (await (await page.request.get('/api/incident')).json()).case.guardrails
        .find((g: { id: string }) => g.id !== original.draft.guardrail).id
      : incident === 'kms-001' ? !original.draft.writer : 'other-submission/'
    await button(step).click()
    await page.route(url, async route => {
      const request = route.request().postDataJSON()
      request.draft[field] = other
      const response = await route.fetch({ postData: request })
      expect(response.ok()).toBe(true)
      await route.abort()
    }, { times: 1 })
    await button(check).click()
    await button('Reload').click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toHaveAccessibleName('Different answers graded')
    await expect(button('View saved grade')).toHaveCount(0)
    await expect(button('Restore draft')).toHaveCount(0)
    await dialog.getByText('Preview unsaved answers', { exact: false }).click()
    await expect(dialog.locator('.backup-change')).toHaveCount(1)
    const [file] = await Promise.all([page.waitForEvent('download'), button('Download backup').click()])
    expect(JSON.parse(await readFile(await file.path(), 'utf8')).draft).toEqual(original.draft)
    await button('Keep saved version').click()
    await expect(dialog).toBeHidden()
    const updated = await current()
    expect(updated.draft[field]).toBe(other)
    expect(updated.revision).toBe(original.revision + 1)

    // A matching submission still opens the debrief, with no second write.
    await restart()
    const reset = await current()
    await button(step).click()
    await page.route(url, async route => {
      await route.fetch()
      await route.abort()
    }, { times: 1 })
    await button(check).click()
    await button('Reload').click()
    await expect(dialog).toHaveAccessibleName('Grade saved')
    await expect(button('Download backup')).toHaveCount(0)
    await button('View saved grade').click()
    await expect(dialog).toBeHidden()
    expect((await current()).revision).toBe(reset.revision + 1)
  })
}

test('A restored grade with the same counters and score must still match the submitted evidence', async ({ page: parent }) => {
  await withTemporaryLab(parent, { worksheet: true }, async (page, origin) => {
    for (const [incident, path, result, baseline] of [
      ['iam-001', 'incident', '.score', 1], ['s3-003', 'recovery', '.rr-result', 4],
      ['trail-001', 'trail', '.ta-score', 1], ['kms-001', 'kms', '.km-score', 1],
    ] as const) {
      const url = origin + '/api/' + path
      const original = await page.request.get(url)
      const earlier = await page.request.post(origin + '/api/history', {
        headers: { Origin: origin, 'X-Lab-Workspace': original.headers()['x-lab-workspace'] },
        data: { scenario: incident, attempt: 1, revision: baseline },
      })
      const { copy } = await earlier.json()
      const view = await original.json()
      const saved = view.state ?? view
      const field = path === 'recovery' ? 'replay' : 'draft'
      expect(copy.report.score).toBe(saved.report.score)
      expect(copy[field]).not.toEqual(saved[field])
      for (const change of ['answers', 'report']) {
        await page.goto(origin + '/' + incident)
        await expect(page.locator(result)).toBeVisible()
        // A valid response may serialize identical object keys in another order.
        let altered = false
        await page.route(url, async route => {
          const data = JSON.parse(JSON.stringify(view))
          const state = data.state ?? data
          state[field] = Object.fromEntries(Object.entries(state[field]).reverse())
          if (altered && change === 'answers') state[field] = copy[field]
          if (altered && change === 'report') {
            if (path === 'incident') state.report.categories[0].hint = 'Changed diagnosis'
            else state.report.checks[0].detail = 'Changed explanation'
          }
          await route.fulfill({ response: original, json: data })
        })
        const recheck = async () => {
          const response = page.waitForResponse(url)
          await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })))
          await (await response).finished()
        }
        await recheck()
        await expect(page.locator(result)).toBeVisible()
        await expect(page.getByText('This grade is out of date')).toHaveCount(0)
        altered = true
        await recheck()
        await expect(page.getByRole('alert')).toContainText('This grade is out of date')
        await expect(page.locator(result)).toBeHidden()
        await expect(page.getByRole('button', { name: 'Download report' })).toHaveCount(0)
        await page.unroute(url)
      }
    }
  })
})

test('A restored audit page checks the revision even when the new score is identical', async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(window, 'BroadcastChannel', { value: undefined }))
  await page.goto('/trail-001')
  await page.getByRole('button', { name: 'Selectors', exact: true }).click()
  await page.getByRole('button', { name: 'Check coverage' }).click()
  await expect(page.locator('.ta-score')).toBeVisible()
  const before = await (await page.request.get('/api/trail')).json()
  await page.route('**/api/trail', route => route.abort())
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await expect(page.getByRole('alert')).toContainText('Showing the last snapshot')
  await expect(page.locator('.ta-score')).toBeVisible()
  await page.unroute('**/api/trail')
  const retry = page.waitForResponse(r => r.url().endsWith('/api/trail') && r.request().method() === 'GET')
  await page.getByRole('button', { name: 'Retry connection' }).click()
  await retry
  await expect(page.getByRole('alert')).toHaveCount(0)
  const { attempt, revision, draft } = before
  const second = await page.request.post('/api/trail', {
    headers: { Origin: new URL(page.url()).origin },
    data: { action: 'grade', attempt, revision, draft },
  })
  expect(second.ok()).toBeTruthy()
  const updated = await second.json()
  expect(updated.report.score).toBe(before.report.score)
  expect(updated.history).toHaveLength(before.history.length + 1)
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })))
  await expect(page.getByRole('alert')).toContainText('This grade is out of date')
  const stored = await (await page.request.get('/api/trail')).json()
  expect(stored.history).toEqual(updated.history)
})
