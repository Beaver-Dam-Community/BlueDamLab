import { test, expect } from '@playwright/test'
import { guideImage } from './guide'
import { readFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'

test('Investigate, repair in two steps and resume a case', { tag: '@guide' }, async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/iam-001')
  await expect(page).toHaveTitle('IAM-001 · BlueDamLab')
  await expect(page.locator('.brand')).toContainText('BlueDamLab')
  await expect(page.locator('.brand img')).toHaveJSProperty('complete', true)
  expect(
    await page.locator('.brand img').evaluate((img: HTMLImageElement) => img.naturalWidth),
  ).toBeGreaterThan(0)
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const checkbox = (name: string) => page.getByRole('checkbox', { name, exact: true })
  await expect(page.getByRole('heading', { name: 'The Forgotten Permission' })).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  for (const width of [1440, 1024, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (process.env.CDL_SCREENSHOTS)
      await page.screenshot({ path: '../dist/iam-' + width + '.png', fullPage: true, animations: 'disabled' })
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await button('Open evidence').click()
  await page.getByText('Investigation hints', { exact: false }).click()
  await button('Reveal hint 1').click()
  await expect(page.getByText('Bound the investigation', { exact: false })).toBeVisible()
  await expect(button('Reveal hint 3')).toHaveCount(0)
  await button('Reveal hint 2').click()
  await button('Reveal hint 3').click()
  await page.getByText('Investigation hints', { exact: false }).click()
  await button('Object versions').click()
  await expect(page.locator('.ledger')).toHaveCount(5)
  await button('EV-004').click()
  await button('IAM').click()
  await expect(page.locator('.event')).toHaveCount(6)
  await button('Previous results').click()
  await expect(page.locator('.event')).toHaveCount(1)
  await button('Trace request').click()
  await expect(page.locator('.path-board button[aria-pressed=true]')).toHaveCount(4)
  await button('Show all paths').click()
  await button('Policy history').click()
  await button('CM-02').click()
  await expect(page.locator('.detail')).toContainText('CreatePolicyVersion')
  await page.getByRole('searchbox').clear()
  await button('IAM').click()
  await expect(page.locator('.event')).toHaveCount(6)
  await page.getByRole('searchbox').fill('CreatePolicyVersion')
  await page.getByText('Raw CloudTrail JSON').click()
  await expect(page.locator('.raw pre')).toContainText('sessionIssuer')
  await button('Cite IAM record').click()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByRole('searchbox').clear()
  await button('S3').click()
  await checkbox('After handover').check()
  await checkbox('Denied only').check()
  await expect(page.locator('.event').first()).toContainText('Denied')
  await checkbox('Denied only').uncheck()
  if (process.env.CDL_SCREENSHOTS) {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }))
    await page.screenshot({ path: '../dist/iam-evidence.png', fullPage: true, animations: 'disabled' })
    await page.setViewportSize({ width: 390, height: 844 })
  }
  await page.getByRole('searchbox').fill('08:51')
  await expect(page.getByText('EV-004').last()).toBeVisible()
  await button('Use as evidence').click()
  await button('Record findings').click()
  await expect(page.getByRole('combobox')).toHaveValue('EV-004')
  await checkbox('shift-handover').check()
  await checkbox('access-desk').check()
  await expect(checkbox('Cite CM-02')).toBeChecked()
  await checkbox('Cite CM-03').check()
  await button('Release operator').click()
  await expect(page.locator('.access-map small[aria-live]')).toContainText('access-desk')
  await button('Edit permissions').click()
  await button('Review duty roster').click()
  await expect(page.getByRole('dialog')).toContainText('Update register')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('heading', { name: 'Remediation' })).toBeVisible()
  await page.getByText('Compare permission paths').click()
  await checkbox('shift-handover / Publish release').uncheck()
  await checkbox('shift-handover / Update register').uncheck()
  await expect(page.locator('.path-board .removed')).toHaveCount(2)
  const duty = page.locator('.duty-preview')
  await duty.getByText('Check a single duty').press('Enter')
  await duty.getByLabel('Role to check').selectOption({ label: 'Release operator' })
  await duty.getByLabel('Operation to check').selectOption({ label: 'Update register' })
  await expect(duty).toContainText('outside its roster')
  await expect(duty.locator('.duty-route').filter({ hasText: 'access-desk' })).toContainText('Still grants access')
  await expect(duty.locator('.duty-route').filter({ hasText: 'shift-handover' })).toContainText('Action removed')
  await button('Find action in shift-handover').press('Enter')
  await expect(checkbox('shift-handover / Update register')).toBeFocused()
  await expect(checkbox('shift-handover / Update register')).toBeInViewport()
  await button('Find assignment for access-desk').click()
  await expect(checkbox('Release operator / access-desk')).toBeFocused()
  await expect(checkbox('Release operator / access-desk')).toBeChecked()
  await page.keyboard.press('Space')
  await expect(duty).toContainText('matches the roster')
  await page.keyboard.press('Space')
  await expect(duty).toContainText('outside its roster')
  await duty.getByText('Check a single duty').click()
  await expect(
    page.locator('.delta tr').filter({ hasText: 'Release operator' }).filter({ hasText: 'Update register' }),
  ).toContainText('Still allowed')
  await button('Before').click()
  await expect(page.locator('.path-board .removed')).toHaveCount(0)
  await button('Changes').click()
  const preview = page.getByText('Inspect IAM policy JSON')
  await preview.click()
  const policy = page.locator('pre')
  await expect(policy).toContainText('s3:GetObject')
  await expect(policy).not.toContainText('s3:PutObject')
  await checkbox('Show original instead of draft').check()
  await expect(policy).toContainText('s3:PutObject')
  await expect(policy).toContainText('register.json')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await preview.click()
  await page.getByRole('radio', { name: /Recheck every/ }).check()
  await button('Validate changes').click()
  await expect(page.getByText('5 of 6 duties verified')).toBeVisible()
  const debrief = page.getByRole('main', { name: 'IAM-001 · Debrief' })
  await expect(debrief).toBeFocused()
  await expect(debrief).toHaveAccessibleDescription('Local score 80 out of 100. 1 category needs review.')
  await button('Review 1 category').press('Enter')
  const category = page.getByRole('group', { name: 'Containment, 15 of 35 points' })
  await expect(category).toBeFocused()
  await expect(category).toBeInViewport()
  await page.keyboard.press('Tab')
  await expect(category.locator('summary')).toBeFocused()
  await expect(button('Review policy')).toBeInViewport()
  await expect(page.locator('.services')).toContainText('Exposure')
  await page.locator('.score-hint summary').first().click()
  await expect(page.getByText(/One cross-desk write is still allowed/)).toBeVisible()
  await button('Inspect decision').click()
  await expect(page.locator('.decision:focus')).toContainText('Update register')
  await expect(page.locator('.decision:focus')).toContainText('access-desk')
  await button('Overview').click()
  await expect(button('Download Markdown')).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await expect(button('Verify on AWS')).toHaveCount(0)
  await expect(page.getByText('80 / 100').first()).toBeVisible()
  await button('Review policy').click()
  await checkbox('Release operator / access-desk').uncheck()
  await expect(page.getByRole('status').first()).toHaveText('Saved locally')
  await page.reload()
  await button('Open menu').click()
  await button('Remediation').click()
  await expect(checkbox('Release operator / access-desk')).not.toBeChecked()
  await page.setViewportSize({ width: 1280, height: 900 })
  await button('Validate changes').click()
  await expect(page.getByText('Case resolved')).toBeVisible()
  await expect(page.getByText('6 of 6 duties verified')).toBeVisible()
  await expect(debrief).toHaveAccessibleDescription('Local score 100 out of 100. Passed.')
  await expect(button('Review 1 category')).toHaveCount(0)
  await expect(page.locator('.services')).toContainText('Enforced')
  await expect(page.locator('.services')).toContainText('+20 points')
  await expect(page.getByRole('progressbar', { name: 'Investigation progress' })).toHaveAttribute(
    'aria-valuenow',
    '100',
  )
  if (process.env.CDL_SCREENSHOTS)
    await page.screenshot({ path: '../dist/ux-overview.png', animations: 'disabled' })
  if (process.env.CDL_SCREENSHOTS)
    await page.locator('.services').screenshot({ path: '../dist/iam-services.png', animations: 'disabled' })
  await page.locator('summary').filter({ hasText: 'Validation history' }).click()
  await expect(page.getByText('Run 2', { exact: false })).toBeVisible()
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }))
  if (process.env.CDL_SCREENSHOTS)
    await page.screenshot({ path: '../dist/iam-complete.png', fullPage: true, animations: 'disabled' })
  await button('Access checks').click()
  await expect(page.locator('.path-board .removed')).toHaveCount(3)
  await guideImage(page, 'iam-changes', { height: 1500, crop: page.locator('.access-map') })
  if (process.env.CDL_SCREENSHOTS) {
    await page.setViewportSize({ width: 1440, height: 1500 })
    await page.locator('.access-map').screenshot({ path: '../dist/iam-changes.png', animations: 'disabled' })
    await page.setViewportSize({ width: 1440, height: 900 })
  }
  await button('Incident report').click()
  await page.getByLabel('Handoff to the release lead').fill('Review the release log.')
  await page.getByLabel('What would you check earlier next time?').fill('Verify all desks first.')
  await expect(page.locator('.analysis')).toContainText('Additional exposure')
  if (process.env.CDL_SCREENSHOTS) {
    for (const [css, name] of [['.analysis', 'report']])
      await page.locator(css).screenshot({ path: '../dist/iam-' + name + '.png', animations: 'disabled' })
  }
  const paper = page.locator('.printed-checks')
  await expect(paper).toBeHidden()
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('.paper-id')).toContainText('BlueDamLab · IAM-001 · INC-1042')
  await expect(paper).toBeVisible()
  await expect(paper.locator('tbody tr')).toHaveCount(6)
  const check = paper.locator('tr').filter({ hasText: 'EV-004' })
  await expect(check.locator('td')).toHaveText(['access-desk, shift-handover', 'None', 'deny', 'deny', 'Pass'])
  await expect(page.locator('.analysis .paper-note')).toHaveText(['Review the release log.', 'Verify all desks first.'])
  await expect(page.locator('.analysis textarea:visible')).toHaveCount(0)
  await expect(page.locator('.access-map')).toBeHidden()
  if (process.env.CDL_SCREENSHOTS) await page.pdf({ path: '../dist/iam-debrief.pdf', format: 'A4' })
  await page.emulateMedia({ media: 'screen' })
  await expect(paper).toBeHidden()
  const md = page.waitForEvent('download')
  await button('Download Markdown').click()
  const incident = await md
  expect(readFileSync(await incident.path(), 'utf8')).toContain('CM-03')
  if (process.env.CDL_SCREENSHOTS) await incident.saveAs('../dist/iam-001-incident.md')
  const download = page.waitForEvent('download')
  expect(readFileSync(await incident.path(), 'utf8')).toContain('Verify all desks first.')
  await page.getByText('Export and print').click()
  await button('Report').click()
  const file = await download
  if (process.env.CDL_SCREENSHOTS) await file.saveAs('../dist/iam-001-report.json')
  const report = JSON.parse(readFileSync(await file.path(), 'utf8'))
  expect(report.report.score).toBe(100)
  expect(report.draft.event).toBe('EV-004')
  const { comparison, ...recalculated } = JSON.parse(
    execFileSync('python', ['-E', '-S', '../lab.py', 'review', await file.path(), '--compare', '--json'], {
      encoding: 'utf8',
    }),
  )
  expect(comparison).toEqual({ matches: true, differences: [] })
  expect(recalculated).toEqual(report.report)
  const verify = page.getByLabel('Verify saved report')
  const details = page.locator('.exports .verify-report')
  await details.locator('summary').click({ timeout: 5000 })
  const original = readFileSync(await file.path())
  const edited = Buffer.from(original.toString().replace('EV-004', 'EV-003'))
  expect(edited).toHaveLength(original.length)
  expect(edited.equals(original)).toBe(false)
  await verify.setInputFiles({ name: 'other.json', mimeType: 'application/json', buffer: edited })
  await expect(details).toContainText('does not match')
  await verify.setInputFiles(await file.path())
  await expect(details).toContainText('Saved report verified')
  await page.reload()
  await expect(page.getByLabel('Handoff to the release lead')).toHaveValue('Review the release log.')
  await page.getByText('Export and print').click()
  await details.locator('summary').click()
  await expect(details).not.toContainText('Saved report verified')
  await verify.setInputFiles(await file.path())
  await expect(details).toContainText('Saved report verified')
  await page.setViewportSize({ width: 320, height: 800 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.setViewportSize({ width: 1440, height: 900 })
  await button('Overview').click()
  await expect(page.getByText('Case resolved')).toBeVisible()
  await button('Restart lab').click()
  await button('Cancel').click()
  await expect(page.getByText('Case resolved')).toBeVisible()
  await button('Restart lab').click()
  // Hold the new briefing in flight. Navigation must not reopen the old answers.
  let release!: () => void
  const gate = new Promise<void>((resolve) => { release = resolve })
  await page.route('**/api/incident', async (route) => {
    await gate
    await route.continue()
  }, { times: 1 })
  const loading = page.waitForRequest('**/api/incident')
  await button('Start new attempt').click()
  await loading
  try {
    await expect(button('Findings')).toBeDisabled()
    await expect(page.locator('.crumb button').last()).toBeDisabled()
  } finally {
    release()
  }
  await button('Findings').click()
  await expect(page.getByRole('combobox')).toHaveValue('')
  await expect(page.locator('.coaching')).toContainText('0/3')
  expect(errors).toEqual([])
})

test('A stale tab can keep a copy but cannot overwrite newer findings', async ({ page, context }) => {
  const tab = await context.newPage()
  for (const p of [page, tab]) {
    await p.goto('/iam-001')
    await p.getByRole('button', { name: 'Findings' }).click()
  }
  await page.getByRole('combobox').selectOption('EV-003')
  await expect(page.getByRole('status').first()).toHaveText('Saved locally')
  await tab.getByRole('combobox').selectOption('EV-002')
  await expect(tab.getByRole('alert')).toContainText('Another tab')
  const copy = tab.waitForEvent('download')
  await tab.getByRole('button', { name: 'Download draft' }).click()
  expect(JSON.parse(readFileSync(await (await copy).path(), 'utf8')).draft.event).toBe('EV-002')
  await tab.getByRole('button', { name: 'Reload' }).click()
  await expect(tab.getByRole('dialog')).toContainText('saved version changed')
  await expect(tab.getByRole('button', { name: 'Restore draft' })).toHaveCount(0)
  await tab.getByText('Preview unsaved answers', { exact: false }).click()
  await expect(tab.locator('.backup-change dd')).toHaveText(['EV-003', 'EV-002'])
  await tab.getByRole('button', { name: 'Keep saved version' }).click()
  await tab.getByRole('button', { name: 'Findings' }).click()
  await expect(tab.getByRole('combobox')).toHaveValue('EV-003')
})

test('AWS checks require explicit confirmation and show incomplete results separately', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const fixture = { region: 'ap-northeast-2', stack: 'fake-training-stack', updated: '2026-01-01 00:00:00' }
  let calls = 0
  await page.route('**/api/incident', async (route) => {
    const data = await (await route.fetch()).json()
    data.awsRegion = fixture.region
    if (calls) data.state.live = { ...fixture, phase: 'error', message: 'Check your AWS login.' }
    await route.fulfill({ json: data })
  })
  await page.route('**/api/live', async (route) => {
    calls++
    const state = await (await page.request.get('/api/incident')).json()
    expect(route.request().postDataJSON()).toEqual({
      attempt: state.state.attempt,
      revision: state.state.revision,
      confirm: true,
    })
    await route.fulfill({ status: 202, json: { ...state.state, live: { ...fixture, phase: 'checking' } } })
  })
  await page.goto('/iam-001')
  await button('Remediation').click()
  await button('Practice guide').click()
  await expect(page.getByRole('dialog')).toContainText('billable resources')
  await expect(page.getByRole('dialog')).not.toContainText('Try two sample grants')
  await button('Back to case').click()
  expect(calls).toBe(0)
  await button('Validate changes').click()
  await button('Verify on AWS').click()
  await expect(page.getByRole('dialog')).toContainText('AWS charges may apply')
  await button('Cancel').click()
  expect(calls).toBe(0)
  await button('Verify on AWS').click()
  await button('Deploy and verify').click()
  await expect(page.getByText('Checking the training account')).toBeVisible()
  await expect(button('Restart lab')).toBeDisabled()
  await expect(page.getByText('Verification incomplete')).toBeVisible()
  await expect(page.getByText('Resolved on AWS')).toHaveCount(0)
  await expect(button('Restart lab')).toBeEnabled()
  expect(calls).toBe(1)
})

test('Console mode starts, grades and ends only the selected session', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const seed = await (await page.request.get('/api/incident')).json()
  const state = { ...seed.state, report: null, revision: 0, console: { phase: 'idle' } }
  const env = {
    region: 'ap-northeast-2',
    stack: 'cdl-test',
    roles: { 'release-operator': 'test-release', 'access-owner': 'test-access' },
    policies: { 'shift-handover': 'example' },
  }
  const calls: string[] = []
  await page.route('**/api/incident', async (route) => {
    if (state.console.phase === 'creating') state.console = { ...env, phase: 'ready' }
    if (state.console.phase === 'grading') {
      state.console = { ...env, phase: 'ready' }
      state.report = {
        score: 55,
        passed: false,
        checks: [],
        categories: [{ name: 'Diagnosis', points: 20, max: 20, hint: '' }],
        console: { stack: env.stack, checked: '12:00 UTC', seconds: 9.2, transport: 'SDK' },
      }
    }
    if (state.console.phase === 'deleting') state.console = { ...env, phase: 'deleted' }
    await route.fulfill({ json: { ...seed, awsRegion: env.region, state } })
  })
  await page.route('**/api/console', async (route) => {
    const { action, ...args } = route.request().postDataJSON()
    expect(args).toEqual({ attempt: state.attempt, revision: state.revision, confirm: true })
    calls.push(action)
    state.revision++
    state.console = {
      ...env,
      phase: action === 'create' ? 'creating' : action === 'grade' ? 'grading' : 'deleting',
    }
    await route.fulfill({ status: 202, json: state })
  })
  await page.goto('/iam-001')
  await button('Remediation').click()
  await button('Practice guide').click()
  await expect(page.getByRole('dialog')).toContainText('leaves the stack running')
  await expect(page.getByRole('dialog')).not.toContainText('Try two sample grants')
  await button('Back to case').click()
  expect(calls).toHaveLength(0)
  await button('Start console lab').click()
  await button('Cancel').click()
  expect(calls).toHaveLength(0)
  await button('Start console lab').click()
  await button('Deploy lab').click()
  await expect(page.getByText('Console lab active')).toBeVisible()
  await expect(button('Restart lab')).toBeDisabled()
  await expect(button('Restore original policy')).toHaveCount(0)
  await page.getByText('Match the exact role names in Entities attached').click()
  await expect(page.getByRole('link', { name: 'Release operator' })).toHaveAttribute(
    'href',
    /roles\/details\/test-release/,
  )
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await button('Schedule cleanup').click()
  await expect(page.getByRole('dialog')).toContainText('30 minutes')
  await button('Cancel').click()
  await button('Check AWS environment').click()
  await expect(page.getByText('AWS snapshot', { exact: false })).toBeVisible()
  await expect(button('Verify on AWS')).toHaveCount(0)
  await expect(page.getByText('Verified in 9.2s · AWS SDK')).toBeVisible()
  await expect(page.locator('.live-notice')).toContainText('Automatic cleanup off')
  await button('Access checks').click()
  await button('Checked').click()
  await expect(page.locator('.access-map')).toContainText('Last graded AWS policy snapshot')
  await page.getByRole('button', { name: /Active · Check or end lab/ }).click()
  await button('End lab').click()
  await button('Delete lab resources').click()
  await expect(page.getByRole('status').filter({ hasText: 'Stack deleted' })).toBeVisible()
  expect(calls).toEqual(['create', 'grade', 'delete'])
})

test('A generated shift survives refresh and rotates on restart', async ({ page }) => {
  const origin = 'http://127.0.0.1:18773'
  await page.goto(origin + '/iam-001')
  const load = async () => (await (await page.request.get(origin + '/api/incident')).json()).case
  const start = await load()
  expect(start.seed).toBeGreaterThan(0)
  await expect(page.locator('.footnote')).toContainText(start.handover.end.slice(0, 5))
  await page.reload()
  await expect(page.locator('.ticket')).toContainText(start.ticket)
  await page.getByRole('button', { name: 'Restart lab' }).click()
  await page.getByRole('button', { name: 'Start new attempt' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect.poll(async () => (await load()).seed).not.toBe(start.seed)
  const next = await load()
  await expect(page.locator('.ticket')).toContainText(next.ticket)
  await expect(page.locator('.footnote')).toContainText(next.handover.end.slice(0, 5))
  await page.getByRole('button', { name: 'Open evidence' }).click()
  await page.getByRole('button', { name: 'Policy history' }).click()
  await expect(page.locator('.ledger')).toHaveCount(next.desk.receipts.length)
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 860 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  if (process.env.CDL_SCREENSHOTS)
    await page.locator('.dossier').screenshot({ path: '../dist/iam-dossier.png', animations: 'disabled' })
})

test('Active AWS lab starts on briefing and remembers investigation context', async ({ page }) => {
  const b = (name: string) => page.getByRole('button', { name, exact: true })
  await page.route('**/api/incident', async (route) => {
    const data = await (await route.fetch()).json()
    data.state.console = { phase: 'ready', stack: 'test-only', region: 'ap-northeast-2' }
    data.state.report = null
    data.awsRegion = 'ap-northeast-2'
    await route.fulfill({ json: data })
  })
  await page.route('**/api/preflight', (route) =>
    route.fulfill({ json: { identity: 'Assumed role', accountSuffix: '0123', region: 'ap-northeast-2' } }),
  )
  await page.goto('/iam-001')
  await expect(page.getByRole('heading', { name: 'The Forgotten Permission' })).toBeVisible()
  await b('Open evidence').click()
  await b('Object versions').click()
  await b('EV-004').click()
  await expect(b('Trace request')).toHaveCount(0)
  await b('IAM').click()
  await expect(page.locator('.event')).toHaveCount(6)
  await page.getByRole('searchbox').fill('PolicyVersion')
  await b('S3').click()
  await expect(page.getByRole('searchbox')).toHaveValue('PolicyVersion')
  await b('Previous results').click()
  await b('Case notes').click()
  await page.getByRole('dialog').getByRole('textbox').fill('Check the UTC window')
  await page.keyboard.press('Escape')
  await page.reload()
  await expect(page.getByRole('searchbox')).toHaveValue('PolicyVersion')
  await expect(page.locator('.side-desk textarea')).toHaveValue('Check the UTC window')
  await expect(b('Record findings')).toBeInViewport()
  if (process.env.CDL_SCREENSHOTS)
    await page.screenshot({ path: '../dist/ux-evidence.png', animations: 'disabled' })
  await b('Remediation').click()
  await b('Check CLI login').click()
  await expect(page.locator('.aws-readiness')).toContainText('Verified on request')
  await expect(page.locator('.aws-readiness')).toContainText('Manual check required')
  await expect(b('Check AWS environment')).toBeInViewport()
  await page.getByRole('checkbox', { name: /I checked my training role/ }).check()
  await expect(page.locator('.aws-readiness')).toContainText('Self-confirmed')
  await b('Findings').click()
  await b('Remediation').click()
  await expect(page.locator('.aws-readiness')).toContainText('Self-confirmed')
  await expect(page.locator('.aws-readiness')).toContainText('Verified on request')
  if (process.env.CDL_SCREENSHOTS)
    await page.screenshot({ path: '../dist/ux-aws.png', animations: 'disabled' })
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Remediation' })).toBeVisible()
  await expect(page.locator('.aws-readiness')).toContainText('Manual check required')
  for (const width of [1440, 1264, 1024, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 720 })
    await expect(b('Check AWS environment')).toBeInViewport()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (process.env.CDL_SCREENSHOTS && width === 390)
      await page.screenshot({ path: '../dist/ux-mobile.png', animations: 'disabled' })
  }
})
test('Support changes clue and graph availability without changing the case', async ({ page }) => {
  const b = (name: string) => page.getByRole('button', { name, exact: true })
  await page.goto('/iam-001')
  await page.locator('.support-control summary').click()
  await b('Medium').click()
  await b('Open evidence').click()
  await page.locator('.coaching summary').click()
  await b('Reveal hint 1').click()
  await expect(b('Reveal hint 2')).toHaveCount(0)
  await expect(page.locator('.path-board')).toBeVisible()
  await b('Practice guide').click()
  await b('Hard').click()
  await expect(page.getByRole('dialog')).toContainText('Hard investigation')
  await b('Back to case').click()
  await expect(page.locator('.coaching')).toHaveCount(0)
  await expect(page.locator('.path-board')).toHaveCount(0)
  await page.getByText('Original permissions', { exact: true }).first().click()
  await expect(page.locator('.policy-docs')).toContainText('s3:GetObject')
  await b('Remediation').click()
  await expect(page.locator('.duty-preview')).toHaveCount(0)
  await expect(b('Validate changes')).toBeInViewport()
  await b('Validate changes').click()
  await expect(page.locator('.score')).toBeVisible()
  await expect(page.locator('.services')).toHaveCount(0)
  await expect(b('Access checks')).toHaveCount(0)
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('.score')).toBeVisible()
  await expect(page.locator('.printed-checks')).toHaveCount(0)
})

test('Console links use the verified deployment and failures never show empty attachments', async ({
  page,
}) => {
  const b = (name: string) => page.getByRole('button', { name, exact: true })
  await page.route('**/api/incident', async (route) => {
    const data = await (await route.fetch()).json()
    data.state.console = {
      phase: 'ready',
      stack: 'test-only',
      region: 'ap-northeast-2',
      accountSuffix: '0123',
      roles: { 'release-operator': 'test-role' },
      policies: { 'shift-handover': 'test-name-' + 'x'.repeat(53) },
    }
    data.awsRegion = 'ap-northeast-2'
    await route.fulfill({ json: data })
  })
  let calls = 0
  await page.route('**/api/desk', async (route) => {
    expect(route.request().postDataJSON()).toEqual({ stack: 'test-only' })
    if (calls++) return route.fulfill({ status: 400, json: { error: 'Failed to read IAM.' } })
    await route.fulfill({
      json: {
        checked: '2026-10-01T12:00:00Z',
        account: '000000000123',
        assignments: { 'release-operator': ['shift-handover'] },
      },
    })
  })
  await page.goto('/iam-001')
  await b('Remediation').click()
  await b('Load IAM links').click()
  await expect(page.getByRole('link', { name: 'Switch role' })).toHaveAttribute(
    'href',
    /account=000000000123&roleName=CDL-IAM001-Operator/,
  )
  await expect(page.getByRole('link', { name: 'shift-handover' })).toHaveAttribute(
    'href',
    /policies\/details\/arn.*000000000123.*test-name/,
  )
  await expect(page.locator('.iam-policy')).toContainText('Attached to · Release operator')
  await expect(page.locator('.console-desk')).toContainText('2026-10-01 12:00:00 UTC')
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain('000000000123')
  for (const width of [1440, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 800 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await b('Refresh assignments').click()
  await expect(page.getByRole('alert')).toContainText('Assignments unavailable')
  await expect(page.getByText('No desk roles', { exact: false })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'shift-handover' })).toHaveCount(0)
})
