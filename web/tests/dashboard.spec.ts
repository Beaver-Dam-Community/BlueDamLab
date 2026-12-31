import { expect, test } from '@playwright/test'
import { guideImage } from './guide'

// Keep both attempts independent of parallel tests that grade and restart them.
test.use({ baseURL: 'http://127.0.0.1:18774' })

test('The incident picker explains local practice and resumes the correct step', { tag: '@guide' }, async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveTitle('Incidents · BlueDamLab')
  await expect(page.getByText(/No AWS account required/)).toBeVisible()
  const iam = page.getByRole('link', { name: /IAM-001/ })
  const s3 = page.getByRole('link', { name: /S3-003/ })
  await expect(page.getByRole('link').first()).toHaveAttribute('href', '/iam-001')
  await expect(iam).toHaveAttribute('href', '/iam-001')
  await expect(s3).toHaveAttribute('href', '/s3-003')
  await expect(iam).toContainText('Not started')
  await expect(s3).toContainText('Not started')
  await guideImage(page, 'dashboard', { include: page.locator('.incident-entry') })
  if (process.env.CDL_SCREENSHOTS)
    await page.screenshot({ path: '../dist/dashboard.png', animations: 'disabled' })
  await page.getByRole('button', { name: 'How it works' }).click()
  await expect(page.getByRole('dialog')).toContainText('S3-003')
  await expect(page.getByRole('dialog')).toContainText('--port 18774')
  await page.keyboard.press('Escape')
  for (const width of [1440, 1024, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await expect(page.locator('.incident-art').first()).toBeVisible()
  }
  await iam.click()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('button', { name: 'Evidence', exact: false }).first().click()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('link', { name: 'All incidents' }).click()
  await expect(iam).toContainText('Resume incident')
  await expect(iam).toContainText('Step 2 · Evidence')
  await expect(s3).toContainText('Not started')
  await iam.click()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await expect(page.locator('nav [aria-current]')).toContainText('Evidence')
  await page.getByRole('link', { name: 'All incidents' }).click()
  await s3.click()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('button', { name: 'Evidence', exact: true }).click()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('link', { name: 'All incidents' }).click()
  await expect(s3).toContainText('Resume incident')
  await expect(s3).toContainText('Step 2 · Evidence')
  await s3.click()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await expect(page.locator('nav [aria-current]')).toContainText('Evidence')
})

test('Dashboard separates stale grades, zero, cleanup and active AWS state', async ({ page }) => {
  let ended = false
  await page.route('**/api/dashboard', (route) =>
    route.fulfill({
      json: {
        iam: { attempt: 1, seed: 0, mode: 'local', phase: 'idle', edited: true, recheck: true, score: null },
        s3: {
          attempt: 1,
          mode: 'aws',
          phase: ended ? 'deleted' : 'ready',
          edited: true,
          recheck: false,
          score: ended ? 100 : 0,
        },
      },
    }),
  )
  await page.goto('/')
  const iam = page.getByRole('link', { name: /IAM-001/ })
  const s3 = page.getByRole('link', { name: /S3-003/ })
  await expect(iam).toContainText('Recheck needed')
  await expect(iam).not.toContainText('Last grade')
  await expect(page.getByText(/Charges may apply/)).toContainText('S3-003 only')
  await expect(s3).toContainText('Last grade 0/100')
  await expect(s3).toContainText('Return to lab')
  ended = true
  await page.reload()
  await expect(s3).toContainText('Lab ended')
  await expect(s3).toContainText('Last grade 100/100')
  await expect(s3).toContainText('View attempt')
})

test('Report comparison rejects incomplete files and discards stale responses', async ({ page }) => {
  let requests = 0
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/compare', async route => {
    requests++
    await pending
    await route.fulfill({ status: 400, json: { error: 'Earlier comparison' } })
  })
  await page.goto('/')
  await page.getByText('Compare saved reports', { exact: true }).click()
  const baseline = page.getByLabel('Baseline report')
  const current = page.getByLabel('Current report')
  const check = page.getByRole('button', { name: 'Compare grades' })
  const file = { name: 'first.json', mimeType: 'application/json', buffer: Buffer.from('{}') }
  await baseline.setInputFiles(file)
  for (const [name, message] of [['report.json.part', 'still downloading'], ['log.jsonl', 'JSON report'],
    ['large.json', '256 KiB']]) {
    await current.setInputFiles({ ...file, name, buffer: name === 'large.json' ? Buffer.alloc(262145) : file.buffer })
    await check.click()
    await expect(page.getByRole('alert')).toContainText(message)
  }
  expect(requests).toBe(0)
  await current.setInputFiles({ ...file, name: 'second.json' })
  const started = page.waitForRequest('**/api/compare')
  await check.click()
  await started
  await expect(check).toBeDisabled()
  await page.getByRole('button', { name: 'Clear files' }).click()
  const done = page.waitForResponse('**/api/compare')
  release()
  await (await done).finished()
  await expect(check).toBeEnabled()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByRole('region', { name: 'Comparison results' })).toHaveCount(0)
})

test('Replaying a check rejects outdated metadata and cancels a pending download on selection change', async ({ page }) => {
  const downloads: string[] = []
  page.on('download', file => downloads.push(file.suggestedFilename()))
  const checked = '2026-01-01 00:00:00'
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  let count = 0
  await page.route('**/api/history', async route => {
    const { scenario, attempt, revision } = route.request().postDataJSON()
    if (!revision) {
      const checks = [3, 2, 1].map(n => ({ revision: n, checked, score: 25 }))
      return route.fulfill({ json: { scenario, attempt, checks, skipped: 0 } })
    }
    const n = ++count
    if (n === 1) return route.abort()
    if (n === 3) await pending
    const copy = { scenario, mode: 'local', attempt, revision, report: { score: n === 2 ? 50 : 25 },
      replayCopy: { source: 'workspace-history', checked } }
    return route.fulfill({ json: { status: 'verified', copy } })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Compare saved reports' }).click()
  await page.getByRole('button', { name: 'Workspace history' }).click()
  const save = page.getByRole('button', { name: /Download replay copy · Earlier/ })
  await save.click()
  await expect(page.getByRole('alert')).toContainText('Could not download')
  await save.click()
  await expect(page.getByRole('alert')).toContainText('saved check changed')
  const aborted = page.waitForEvent('requestfailed', req => req.url().endsWith('/api/history'))
  await save.click()
  await expect(save).toBeDisabled()
  const first = page.getByRole('button', { name: 'Oldest to latest' })
  await first.click()
  await aborted
  await expect(first).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('combobox', { name: 'Earlier check' })).toHaveValue('1')
  await expect(page.getByRole('combobox', { name: 'Later check' })).toHaveValue('3')
  release()
  await expect(save).toHaveAccessibleName(/Revision 1$/)
  await expect(save).toBeEnabled()
  await expect(page.getByRole('alert')).toHaveCount(0)
  expect(downloads).toEqual([])
})

test('Workspace history recovers from an offline list and separates attempts', async ({ page }) => {
  let count = 0
  await page.route('**/api/history', async route => {
    const request = route.request()
    const { scenario, attempt } = request.postDataJSON()
    expect(request.headers()['x-lab-workspace']).toBeTruthy()
    if (++count === 1) return route.abort()
    const checks = scenario === 'iam-001' ? [{ score: 25, revision: 1, checked: '2026-01-01 00:00:00' }] : []
    return route.fulfill({ json: { scenario, attempt, checks, skipped: 1 } })
  })
  await page.goto('/')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.getByText('Compare saved reports', { exact: true }).click()
  await button('Workspace history').click()
  await expect(page.getByRole('alert')).toContainText('Could not load saved checks')
  await button('Refresh list').click()
  await expect(page.locator('.pair-history')).toContainText('No checks available')
  await expect(page.locator('.pair-history')).toContainText('One check was skipped')
  await page.getByRole('combobox', { name: 'Incident', exact: true }).selectOption('iam-001')
  await expect(page.locator('.pair-history')).toContainText('One check available')
  await expect(button('Compare grades')).toHaveCount(0)
  await button('Downloaded files').click()
  await expect(button('Compare grades')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  expect(count).toBe(3)
})

test('An open dashboard stays with its first workspace until an explicit reload', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 620 })
  const posts: string[] = []
  page.on('request', request => {
    if (request.method() === 'POST') posts.push(request.url())
  })
  let replacement = false
  await page.route('**/api/dashboard', async route => {
    const response = await route.fetch()
    const headers = response.headers()
    if (replacement) headers['x-lab-workspace'] = 'different-folder'
    await route.fulfill({ response, headers })
  })
  await page.goto('/')
  const card = page.getByRole('link', { name: /S3-003/ })
  await expect(card).toBeVisible()
  const refresh = () => page.evaluate(() => window.dispatchEvent(new Event('focus')))
  replacement = true
  await refresh()
  const warning = page.getByRole('heading', { name: 'Workspace changed' })
  await expect(warning).toBeVisible()
  await expect(page.getByRole('alert')).toContainText('original workspace')
  await expect(card).toHaveCount(0)
  await expect(page.getByText(/Local practice/)).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  replacement = false
  await page.getByRole('button', { name: 'Check original' }).click()
  await expect(card).toBeVisible()
  replacement = true
  await refresh()
  await expect(warning).toBeVisible()
  await page.getByRole('button', { name: 'Open new lab' }).click()
  await expect(card).toBeVisible()
  expect(posts).toEqual([])
})

test('A demo started between the page and the first read cannot appear as persistent practice', async ({ page }) => {
  await page.route('**/api/dashboard', async route => {
    const response = await route.fetch()
    await route.fulfill({ response, headers: { ...response.headers(), 'x-lab-demo': 'replacement-demo' } })
  }, { times: 1 })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Workspace changed' })).toBeVisible()
  await expect(page.getByText(/Local practice/)).toHaveCount(0)
  await page.getByRole('button', { name: 'Open new lab' }).click()
  await expect(page.getByRole('link', { name: /S3-003/ })).toBeVisible()
})

test('Reusing the browser address keeps steps and IAM notes with their original workspace', async ({ page }) => {
  let workspace = 'original'
  await page.route('**/api/**', async route => {
    const response = await route.fetch()
    await route.fulfill({ response, headers: { ...response.headers(), 'x-lab-workspace': workspace } })
  })
  const cards = ['IAM-001', 'S3-003', 'TRAIL-001', 'KMS-001'].map(id => page.getByRole('link', { name: new RegExp(id) }))
  const notes = page.locator('.side-desk textarea')
  for (const route of ['/s3-003', '/trail-001', '/kms-001', '/iam-001']) {
    await page.goto(route)
    await page.getByRole('button', { name: 'Evidence', exact: false }).first().click()
    if (route === '/iam-001') await notes.fill('Keep this with the first shift.')
  }
  await page.goto('/')
  for (const card of cards) await expect(card).toContainText('Step 2 · Evidence')
  workspace = 'second'
  await page.reload()
  for (const card of cards) await expect(card).toContainText('Not started', { timeout: 2000 })
  await cards[0].click()
  await expect(page.getByRole('main')).toHaveAccessibleName(/Briefing/)
  await page.getByRole('button', { name: 'Evidence', exact: false }).first().click()
  await expect(notes).toHaveValue('')
  await notes.fill('Separate investigation')
  workspace = 'original'
  await page.goto('/')
  for (const card of cards) await expect(card).toContainText('Step 2 · Evidence')
  await cards[0].click()
  await expect(notes).toHaveValue('Keep this with the first shift.')
})

test('Unscoped older notes stay readable without replacing notes in a new workspace', async ({ page }) => {
  await page.goto('/')
  const oldKey = 'iam001/v1/local/1/0'
  const saved = JSON.stringify({ page: 2, note: 'Legacy log', handoff: 'Older handoff', reflection: 'Older review',
    search: { query: '' }, support: 'Easy' })
  await page.evaluate(([key, value]) => localStorage.setItem(key, value), [oldKey, saved])
  await page.goto('/iam-001')
  await expect(page.getByRole('main')).toHaveAccessibleName(/Briefing/)
  await page.getByRole('button', { name: 'Evidence', exact: false }).first().click()
  const notes = page.locator('.side-desk textarea')
  await expect(notes).toHaveValue('')
  await notes.fill('Working notes')
  await page.reload()
  await expect(notes).toHaveValue('Working notes')
  const desk = page.locator('.side-desk')
  await expect(desk.getByText('Legacy log')).toBeHidden()
  await desk.getByText('Earlier browser notes', { exact: true }).click()
  for (const text of ['Legacy log', 'Older handoff', 'Older review'])
    await expect(desk.getByText(text, { exact: true })).toBeVisible()
  await expect(notes).toHaveValue('Working notes')
  expect(await page.evaluate(key => localStorage.getItem(key), oldKey)).toBe(saved)
})

test('Invalid browser filters cannot discard usable IAM notes or break the evidence view', async ({ page }) => {
  await page.goto('/iam-001')
  await page.getByRole('button', { name: 'Evidence', exact: false }).first().click()
  const notes = page.locator('.side-desk textarea')
  await notes.fill('Trace the saved assignment')
  const key = await page.evaluate(() =>
    Object.keys(localStorage).find(name => name.endsWith('/iam001/v1/local/1/0'))!,
  )
  expect(key).toBeTruthy()
  const corrupt = (query: string | null) => page.evaluate(({ key, query }) => {
    const visit = JSON.parse(localStorage.getItem(key)!)
    visit.search = { query, service: 42, desk: null, denied: 'false' }
    visit.previous = { query: [], service: true }
    visit.hints = -99
    visit.finished = 'invalid'
    visit.handoff = 'Pass this on'
    visit.reflection = ['incomplete']
    localStorage.setItem(key, JSON.stringify(visit))
  }, { key, query })
  for (const query of [null, 'EV-004']) {
    await corrupt(query)
    await page.reload()
    await expect(page.getByRole('main')).toHaveAccessibleName(/Evidence/)
    await expect(notes).toHaveValue('Trace the saved assignment')
    await expect(page.getByRole('searchbox')).toHaveValue(query || '')
    await expect(page.getByRole('button', { name: 'All', exact: true })).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByRole('checkbox', { name: 'Denied only' })).not.toBeChecked()
    await expect.poll(() => page.evaluate(key => JSON.parse(localStorage.getItem(key)!), key))
      .toMatchObject({ handoff: 'Pass this on', reflection: '', hints: 0, finished: 0 })
  }
})

test('An unreadable browser visit is retained before a new one is saved', async ({ page }) => {
  await page.goto('/iam-001')
  await expect(page.getByRole('main')).toBeVisible()
  const key = await page.evaluate(() =>
    Object.keys(localStorage).find(name => name.endsWith('/iam001/v1/local/1/0'))!,
  )
  expect(key).toBeTruthy()
  const broken = '{"note":"Only part of the draft'
  await page.evaluate(([key, raw]) => localStorage.setItem(key, raw), [key, broken])
  await page.reload()
  await expect(page.getByRole('main')).toHaveAccessibleName(/Briefing/)
  await page.getByRole('button', { name: 'Evidence', exact: false }).first().click()
  await page.locator('.side-desk textarea').fill('A fresh note')
  await page.reload()
  await expect(page.locator('.side-desk textarea')).toHaveValue('A fresh note')
  const originals = await page.evaluate(key => Object.keys(localStorage)
    .filter(k => k.startsWith(key + '/unreadable/')).map(k => localStorage.getItem(k)), key)
  expect(originals).toEqual([broken])
})

test('Changing evidence filters in a second tab leaves the latest notebook intact', async ({ page, context }) => {
  await page.goto('/iam-001')
  await page.getByRole('button', { name: 'Evidence', exact: false }).first().click()
  const notes = page.locator('.side-desk textarea')
  await notes.fill('One open question')
  const other = await context.newPage()
  await other.goto('/iam-001')
  const nextNotes = other.locator('.side-desk textarea')
  await expect(nextNotes).toHaveValue('One open question')
  await notes.fill('Follow up with dispatch')
  await other.getByRole('searchbox').fill('EV-004')
  await expect(nextNotes).toHaveValue('Follow up with dispatch')
  await other.reload()
  await expect(other.getByRole('searchbox')).toHaveValue('EV-004')
  await expect(nextNotes).toHaveValue('Follow up with dispatch')
  await nextNotes.clear()
  await page.getByRole('button', { name: 'IAM', exact: true }).click()
  await page.reload()
  await expect(notes).toHaveValue('')
  await expect(page.getByRole('button', { name: 'IAM', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await other.close()
})

test('Keyboard browsing takes one tab stop and never submits a CloudTrail record', async ({ page }) => {
  const posts: string[] = []
  page.on('request', r => { if (r.method() === 'POST') posts.push(r.url()) })
  await page.goto('/iam-001')
  await expect(page.getByRole('main')).toHaveAccessibleName(/Briefing/)
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to case' })).toBeFocused()
  await page.keyboard.press('Enter')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Open evidence' })).toBeFocused()
  await page.keyboard.press('Enter')
  const events = page.getByRole('toolbar', { name: 'CloudTrail events' })
  const preview = (id: string) => events.getByRole('button', { name: new RegExp(id) })
  await expect(events.getByRole('button')).toHaveCount(17)
  await expect(events.locator('[tabindex="0"]')).toHaveCount(1)
  await page.getByRole('checkbox', { name: 'Denied only' }).press('Tab')
  await expect(preview('CT-01')).toBeFocused()
  await page.keyboard.press('End')
  await expect(preview('CT-07')).toBeFocused()
  await page.keyboard.press('ArrowUp')
  await expect(preview('EV-004')).toBeFocused()
  await expect(preview('EV-004')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.detail')).toContainText('EV-004')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Use as evidence' })).toBeFocused()
  await page.keyboard.press('Shift+Tab')
  await expect(preview('EV-004')).toBeFocused()
  await page.setViewportSize({ width: 320, height: 640 })
  await page.keyboard.press('Home')
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('ArrowDown')
  await expect(preview('CM-02')).toBeFocused()
  await expect(preview('CM-02')).toBeInViewport()
  await expect(preview('CM-02').locator('code').last()).toBeVisible()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Cite IAM record' })).toBeFocused()
  await page.keyboard.press('Tab')
  await page.keyboard.press('Tab')
  const skip = page.getByRole('button', { name: 'Skip to Record findings' })
  await expect(skip).toBeFocused()
  await expect(skip).toBeInViewport()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Record findings', exact: true })).toBeFocused()
  await expect(page.getByRole('main')).toHaveAccessibleName(/Evidence/)
  await page.getByRole('searchbox').fill('PutObject')
  await expect(events.getByRole('button')).toHaveCount(5)
  await expect(events.locator('[tabindex="0"]')).toHaveCount(1)
  await page.getByRole('searchbox').fill('no such record')
  await expect(events).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Clear filter', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Record findings', exact: true }).press('Enter')
  const next = page.getByRole('button', { name: 'Skip to Edit permissions' })
  await page.getByRole('checkbox', { name: 'Cite CM-06' }).press('Tab')
  await expect(next).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Edit permissions', exact: true })).toBeFocused()
  await expect(page.getByRole('main')).toHaveAccessibleName(/Findings/)
  expect(posts).toEqual([])
})

test('A failed read keeps working incidents and report files available through a retry', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 600 })
  const requests: string[] = []
  let missing = ['s3', 'trail', 'kms']
  await page.route('**/api/dashboard', async route => {
    const response = await route.fetch()
    const summary = await response.json()
    for (const incident of missing) summary[incident] = null
    await route.fulfill({ response, json: summary })
  })
  page.on('request', request => {
    if (request.method() === 'POST') requests.push(new URL(request.url()).pathname)
  })
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('TRAIL-001, KMS-001, S3-003')
  await expect(page.locator('a.incident-entry')).toHaveCount(1)
  await expect(page.getByRole('link', { name: /IAM-001/ })).toBeVisible()
  for (const name of ['S3-003', 'TRAIL-001', 'KMS-001']) {
    const card = page.getByRole('article', { name })
    await expect(card).toContainText('Progress unavailable')
    await card.getByText('Recover a saved report').click()
    await expect(card.getByText('python lab.py reports ' + name.toLowerCase())).toBeVisible()
    await expect(card).toContainText('--workspace DIR')
    await expect(card).not.toContainText(/Not started|Last grade|Start incident/)
  }
  await page.getByRole('button', { name: 'How it works' }).click()
  await expect(page.getByRole('dialog')).not.toContainText('Try S3-003 first')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Compare saved reports' }).click()
  await page.getByRole('button', { name: 'Workspace history' }).click()
  const list = page.getByRole('combobox', { name: 'Incident', exact: true })
  await expect(list).toHaveValue('iam-001')
  await expect(list.getByRole('option')).toHaveCount(1)
  await expect(page.locator('.pair-history')).toContainText(/checks? available/i)
  await page.getByRole('button', { name: 'Downloaded files' }).click()
  const baseline = page.getByLabel('Baseline report')
  await baseline.setInputFiles({ name: 'earlier.json', mimeType: 'application/json', buffer: Buffer.from('{}') })
  missing = ['iam', 's3', 'trail', 'kms']
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByRole('article')).toHaveCount(4)
  await expect(page.getByText(/No AWS account required/)).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Workspace history' })).toHaveCount(0)
  await expect(baseline).toHaveValue(/earlier.json$/)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  missing = []
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.locator('a.incident-entry')).toHaveCount(4)
  await expect(baseline).toHaveValue(/earlier.json$/)
  expect(requests).toEqual(['/api/history'])
})

test('A missing demo or console attempt never suggests reading saved local reports', async ({ page }) => {
  let consoleMode = false
  await page.route('**/api/dashboard', async route => {
    const response = await route.fetch()
    const data = await response.json()
    data.trail = null
    if (consoleMode) data.s3.mode = 'aws'
    await route.fulfill({ response, json: data })
  })
  for (const url of ['http://127.0.0.1:18775/', '/']) {
    await page.goto(url)
    await expect(page.getByRole('article', { name: 'TRAIL-001' })).toContainText('Progress unavailable')
    await expect(page.getByText('Recover a saved report')).toHaveCount(0)
    consoleMode = true
  }
})

test('Every incident offers a way back when its draft cannot be read', async ({ page }) => {
  for (const [id, route] of [
    ['iam-001', 'incident'], ['s3-003', 'recovery'], ['trail-001', 'trail'], ['kms-001', 'kms'],
  ]) {
    await page.route('**/api/' + route, request => request.fulfill({ status: 503, json: { error: 'Unreadable' } }))
    await page.goto('/' + id)
    await expect(page.getByRole('heading', { name: 'Workspace unavailable' })).toBeVisible()
    await expect(page.getByRole('alert')).toContainText('keep the original workspace')
    await expect(page.getByRole('button', { name: 'Reload', exact: true })).toBeVisible()
    await page.getByRole('link', { name: 'All incidents' }).click()
    await expect(page.getByRole('heading', { name: 'Choose an incident' })).toBeVisible()
  }
})

test('Unavailable status never presents a fresh attempt or an offline guarantee', async ({ page }) => {
  await page.route('**/api/dashboard', (route) =>
    route.fulfill({ status: 503, json: { error: 'Unavailable' } }),
  )
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('Could not read')
  await expect(page.getByText(/No AWS account required/)).toHaveCount(0)
  await page.unroute('**/api/dashboard')
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByRole('link', { name: /IAM-001/ })).toBeVisible()
})
