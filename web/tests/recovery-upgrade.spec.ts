import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import type { Session } from '../src/Recovery'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const narrow = async (page: Page) => {
  await page.setViewportSize({ width: 320, height: 850 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
}
const checked = '2026-12-30T05:19:25Z'
const account = '000000000000'

async function sample(page: Page): Promise<Session> {
  const data: Session = await (await page.request.get('/api/recovery')).json()
  const receipt = { release: 'REL-204', dock: 'East', crates: 17, seal: 'NL-3707' }
  const west = { ...receipt, dock: 'West' }
  return {
    ...data,
    mode: 'aws',
    receipt,
    signed: '08:32',
    event: 'CT-02',
    choice: 'r02',
    env: {
      phase: 'ready',
      bucket: 'cdl-s3003-000000000000-0123456789abcdef',
      account,
      region: 'ap-northeast-2',
    },
    events: [
      ['EV-003', '08:22:00', 'Operator', 'register.json', 'r02'],
      ['EV-004', '08:27:00', 'Operator', 'release.json', 'p02'],
      ['CT-02', '08:34:00', 'Owner', 'register.json', 'r01'],
      ['EV-002', '08:39:00', 'Operator', 'register.json', 'r03'],
    ],
    versions: [
      { ref: 'r02', content: receipt, version: 'original-02' },
      { ref: 'r01', content: west, version: 'original-01' },
      { ref: 'r03', content: { ...west, seal: 'NL-3724' }, version: 'original-03' },
    ],
    observation: undefined,
    report: {
      checked,
      score: 100,
      passed: true,
      current: 'recovered',
      versions: 4,
      markers: 0,
      evidence: { event: 'CT-02', choice: 'r02' },
      checks: [
        { name: 'Dispatch reader', passed: true, points: 10, max: 10, detail: 'Ordinary read passed.' },
      ],
    },
    history: [
      { checked, score: 50 },
      { checked, score: 100 },
    ],
  }
}

test('Timeline compares consecutive register saves across approval without changing answers', async ({
  page,
}) => {
  const s = await sample(page)
  const calls: string[] = []
  await page.route('**/api/recovery', (route) => {
    if (route.request().method() === 'POST') calls.push(route.request().postDataJSON().action)
    return route.fulfill({ json: s })
  })
  await page.goto('/s3-003')
  await expect(page).toHaveTitle('S3-003 · BlueDamLab')
  await expect(page.locator('.brand')).toContainText('BlueDamLab')
  await button(page, 'Evidence').click()
  await button(page, 'Dismiss').click()
  const events = page.locator('.rr-incident li')
  await expect(events).toHaveCount(5)
  await expect(events.nth(1)).toContainText('Separate object')
  await expect(events.nth(2)).toContainText('08:32 UTC')
  await expect(events.nth(3)).toContainText('dock East → West')
  await expect(events.nth(4)).toContainText('seal NL-3707 → NL-3724')
  await expect(events.nth(4)).not.toContainText('dock')
  await expect(page.getByLabel('Compare from')).toHaveValue('r02')
  await expect(page.getByLabel('Compare to')).toHaveValue('r01')
  await page.getByLabel('Compare from').selectOption('Receipt')
  await page.getByLabel('Compare to').selectOption('r03')
  await expect(page.locator('.rr-pair .rr-delta')).toHaveCount(2)
  await page.getByLabel('Compare to').selectOption('r02')
  await expect(page.locator('.rr-pair')).toContainText('0 fields changed')
  await page.getByText('View event JSON').click()
  await expect(page.locator('.rr-trail pre')).toContainText('original-01')
  await expect(page.locator('.rr-version[aria-pressed=true]')).toContainText('r02')
  expect(calls).toEqual([])
  if (process.env.CDL_SCREENSHOTS)
    await page.locator('.rr-trail').screenshot({ path: '../dist/s3-timeline.png' })
  await narrow(page)
})

test('Resume after server authentication failure checks access and previews without mutation', async ({
  page,
}) => {
  const s = await sample(page)
  const calls: string[] = []
  await page.route('**/api/recovery', (route) => {
    const action = route.request().postDataJSON()?.action
    if (action) calls.push(action)
    if (action === 'preflight' && calls.length === 1)
      return route.fulfill({ status: 400, json: { error: 'AWS sign-in failed.' } })
    if (action === 'preflight') return route.fulfill({ json: { ...s, verifiedAccount: account } })
    if (action === 'refresh')
      return route.fulfill({
        json: {
          ...s,
          observation: {
            current: 'upload',
            observed: checked,
            timeline: [{ id: 'upload', matches: 'r02', original: null, modified: checked }],
            intact: ['r01', 'r02', 'r03'],
            statusIntact: true,
            versioning: true,
            markers: 0,
          },
        },
      })
    return route.fulfill({ json: s })
  })
  await page.goto('/s3-003')
  await expect(page.locator('.rr-resume')).toContainText('CT-02')
  expect(calls).toEqual([])
  await button(page, 'Recheck server access').click()
  await expect(page.getByRole('alert')).toContainText('AWS sign-in failed')
  await button(page, 'Recheck server access').click()
  await expect(page.locator('.rr-resume')).toContainText('Operator and reader verified')
  await button(page, 'Inspect existing upload').click()
  await expect(page.locator('.rr-recheck')).toContainText('New upload matches r02')
  await expect(page.locator('.rr-resume')).toHaveCount(0)
  await button(page, 'I requested the S3 download').click()
  await expect(page.locator('.rr-precheck')).toContainText('Waiting for your file check')
  await page.getByLabel('Check downloaded register').setInputFiles({
    name: 'register.tmp',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(s.receipt, null, 2) + '\n'),
  })
  await expect(page.locator('.rr-precheck')).toContainText('Wait for the download to finish')
  expect(calls).toEqual(['preflight', 'preflight', 'refresh'])
})

test('Offline HTML, one export after cleanup, pending reminder and local verification', async ({
  page,
  context,
}) => {
  const s = await sample(page)
  s.events[0][2] = '<img src=x onerror=alert(1)>'
  const calls: string[] = []
  const files: string[] = []
  await page.clock.install()
  page.on('download', (d) => files.push(d.suggestedFilename()))
  await page.route('**/api/recovery', (route) => {
    const action = route.request().postDataJSON()?.action
    if (action) calls.push(action)
    if (action === 'end')
      s.env = { ...s.env, phase: 'deleted', ended: checked, cleanup: { versions: 5, markers: 0 } }
    return route.fulfill({ json: s })
  })
  await page.goto('/s3-003')
  await page.getByRole('button', { name: /^Debrief/ }).click()
  await button(page, 'End lab and save report').click()
  await page.getByLabel('Report format').selectOption('html')
  const pending = page.waitForEvent('download')
  await button(page, 'Delete bucket and download').click()
  const d = await pending
  const name = d.suggestedFilename()
  expect(name).toMatch(/-closed\.html$/)
  const buffer = readFileSync(await d.path())
  const report = await context.newPage()
  await report.setContent(buffer.toString())
  await expect(report.locator('header')).toContainText('BlueDamLab · S3-003')
  await expect(report.locator('header')).toContainText('100 / 100')
  await expect(report.locator('body')).toContainText('5 object versions')
  await expect(report.locator('body')).toContainText('Dispatch reader')
  await expect(report.locator('body')).toContainText('dock East → West')
  await expect(report.locator('img,script,iframe,link')).toHaveCount(0)
  if (process.env.CDL_SCREENSHOTS) await report.screenshot({ path: '../dist/s3-report.png' })
  await narrow(report)
  await page.reload()
  const status = page.locator('.rr-export-status')
  await expect(status).toContainText(name)
  await page.clock.fastForward(121000)
  await expect(status).toContainText('More than two minutes')
  await button(page, 'Download HTML').click()
  const verify = page.getByLabel('Verify saved report')
  await verify.setInputFiles({ name, mimeType: 'text/html', buffer: Buffer.alloc(buffer.length) })
  await expect(status).toContainText('Could not verify')
  await verify.setInputFiles({ name, mimeType: 'text/html', buffer })
  await expect(status).toContainText('Saved report verified')
  await narrow(page)
  expect(files).toEqual([name])
  expect(calls).toEqual(['end'])
})

test('Closing without a grade keeps cleanup separate and the saved JSON can be verified', async ({
  page,
}) => {
  const s = await sample(page)
  s.report = null
  s.history = []
  let endings = 0
  await page.route('**/api/recovery', (route) => {
    if (route.request().method() === 'POST') {
      expect(route.request().postDataJSON().action).toBe('end')
      endings++
      s.env = { ...s.env, phase: 'deleted', ended: checked, cleanup: { versions: 4, markers: 0 } }
    }
    return route.fulfill({ json: s })
  })
  await page.goto('/s3-003')
  await button(page, 'Recovery').click()
  await button(page, 'End S3 lab').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('checkbox')).not.toBeChecked()
  await dialog.getByRole('checkbox').check()
  const pending = page.waitForEvent('download')
  await button(page, 'Delete bucket and download').click()
  const json = await pending
  const buffer = readFileSync(await json.path())
  expect(JSON.parse(buffer.toString())).toMatchObject({ report: null, history: [], cleanup: { versions: 4 } })
  const verify = page.getByLabel('Verify saved report')
  await verify.setInputFiles({ name: 'report.tmp', mimeType: 'application/json', buffer })
  await expect(page.locator('.rr-export-status')).toContainText('Could not verify')
  await verify.setInputFiles({ name: 'report (1).json', mimeType: 'application/json', buffer })
  await expect(page.locator('.rr-export-status')).toContainText('Saved report verified')
  const second = page.waitForEvent('download')
  await button(page, 'Download HTML').click()
  const html = readFileSync(await (await second).path(), 'utf8')
  expect(html).toContain('No final grade')
  expect(html).toContain('4 object versions')
  expect(html).not.toContain('Recovery verified')
  expect(endings).toBe(1)
})
