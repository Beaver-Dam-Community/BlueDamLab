import { test, expect } from '@playwright/test'
import { guideImage } from './guide'
import { readFileSync } from 'node:fs'
import type { Session } from '../src/Recovery'

test('Investigate, recover, retain the evidence, export and start a new register', { tag: '@guide' }, async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  const b = (name: string) => page.getByRole('button', { name, exact: true })
  const widths = async (label: string) => {
    for (const width of [1440, 1024, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 890 })
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
        label + ' ' + width,
      ).toBeLessThanOrEqual(width)
      if (process.env.CDL_SCREENSHOTS && [1440, 390].includes(width))
        await page.screenshot({ path: '../dist/register-' + label + width + '.png', animations: 'disabled' })
    }
    await page.setViewportSize({ width: 1280, height: 860 })
  }
  await page.goto('/')
  await page.getByRole('link', { name: /S3-003/ }).click()
  await expect(page.getByRole('heading', { name: 'The Last Approved Register' })).toBeVisible()
  await widths('brief')
  await b('Review evidence').click()
  const incident: Session = await (await page.request.get('/api/recovery')).json()
  const source = incident.versions.find(
    (v) => JSON.stringify(v.content) === JSON.stringify(incident.receipt),
  )!
  const event = incident.events.find((e) => e[3] === 'register.json' && e[1].slice(0, 5) > incident.signed)!
  await expect(page.locator('.rr-receipt')).toContainText(incident.signed)
  const evidence = page.getByRole('button', { name: new RegExp(event[0]) })
  const revision = page.getByRole('button', { name: new RegExp('^' + source.ref) })
  for (const button of [evidence, revision]) {
    await button.press('Enter')
    await expect(button).toHaveAttribute('aria-pressed', 'true')
    await expect(button).toBeFocused()
  }
  await widths('evidence')
  await b('Open recovery').click()
  await widths('bucket')
  await b('Check recovery').click()
  await expect(page.locator('.rr-result')).toContainText('50 / 100')
  await expect(page.locator('.rr-lessons')).toContainText('Make a new current version')
  const main = page.getByRole('main', { name: 'S3-003 · Debrief' })
  await expect(main).toBeFocused()
  await expect(main).toHaveAccessibleDescription('Local score 50 out of 100. 3 checks need review.')
  const graded: Session = await (await page.request.get('/api/recovery')).json()
  const checks = graded.report!.checks
  expect(checks).toHaveLength(7)
  const max = Object.fromEntries(checks.map(check => [check.name, check.max]))
  await b('Practice guide').click()
  const help = page.getByRole('dialog', { name: 'S3 recovery guide' })
  await expect(help.locator('dt')).toHaveText(['Findings', 'Recovery', 'Preservation', 'Service'])
  await expect(help.locator('dt + dd')).toHaveText([
    max['Incident evidence'] + max['Recovery source'] + ' points',
    max['Approved contents'] + max['New current version'] + ' points',
    max['Evidence intact'] + ' points',
    max['Neighboring object'] + max['Dispatch reader'] + ' points',
  ])
  await b('Back to case').click()
  await b('Review 3 checks').press('Enter')
  await expect(page.getByRole('group', { name: 'Approved contents, 0 of 30 points' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('group', { name: 'New current version, 0 of 10 points' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('group', { name: 'Dispatch reader, 0 of 10 points' })).toBeFocused()
  await b('Review recovery').click()
  const original = incident.versions.at(-1)!
  await b('Copy ' + original.version + ' as current').click()
  await b('Check recovery').click()
  await expect(page.locator('.rr-result')).toContainText('60 / 100')
  await expect(page.locator('.rr-lessons')).toContainText('Check the contents of the copy')
  await b('Review recovery').click()
  await b('Remove local-copy-1').click()
  await expect(page.getByRole('dialog')).toContainText('simulated copy')
  await expect(page.getByRole('dialog')).toContainText('current version')
  await b('Cancel').click()
  const copy = b('Copy ' + source.version + ' as current')
  await copy.press('Enter')
  await expect(page.getByText('local-copy-2', { exact: true })).toBeVisible()
  await expect(page.locator('.rr-copy-notice')).toContainText('Copied ' + source.version + ' to local-copy-2')
  await expect(copy).toBeFocused()
  await page.reload()
  await expect(page.locator('.rr-summary')).toContainText(source.ref)
  await b('Check recovery').click()
  await expect(page.locator('.rr-result')).toContainText('100 / 100')
  await expect(page.locator('.rr-decisions .good')).toHaveCount(7)
  await expect(main).toHaveAccessibleDescription('Local score 100 out of 100. Passed.')
  await expect(page.locator('.rr-score-change')).toContainText('60 → 100 (+40)')
  await expect(page.locator('.rr-gain .rr-points')).toHaveText(['0 → 30 pts', '0 → 10 pts'])
  await expect(page.locator('.rr-track li')).toHaveCount(5)
  await expect(page.locator('.rr-latest')).toContainText('Matches ' + source.ref)
  await expect(page.locator('.rr-lessons')).toContainText(event[1])
  await expect(page.locator('.rr-lessons')).toContainText(source.ref)
  const changes = (Object.keys(incident.receipt) as (keyof Session['receipt'])[]).filter(
    (k) => original.content[k] !== incident.receipt[k],
  )
  await expect(page.locator('.rr-change .rr-delta')).toHaveCount(changes.length)
  if (changes.length === 2) await expect(page.locator('.rr-lessons')).toContainText('It kept the incorrect')
  await expect(page.getByText('What happened and how to prevent it')).toBeVisible()
  await expect(b('Refresh AWS state')).toHaveCount(0)
  const print = b('Print report')
  await page.evaluate(() => { window.print = () => { document.body.dataset.printed = 'yes' } })
  await print.press('Enter')
  await expect(page.locator('body')).toHaveAttribute('data-printed', 'yes')
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('.paper-id')).toContainText('S3-003')
  await expect(page.locator('.paper-id')).toContainText('Check 3')
  await expect(page.locator('.rr-change')).toBeVisible()
  await expect(page.locator('.rr-track')).toHaveCSS('max-height', 'none')
  await expect(page.locator('.rr-track')).toHaveCSS('overflow', 'visible')
  await expect(page.locator('.rr-history')).toContainText('50 → 60 → 100')
  await expect(print).toBeHidden()
  if (process.env.CDL_SCREENSHOTS) await page.pdf({ path: '../dist/s3-debrief.pdf', format: 'A4' })
  await page.emulateMedia({ media: 'screen' })
  await expect(print).toBeVisible()
  await widths('score')
  await guideImage(page, 's3-debrief', { height: 1200, include: page.locator('.rr-decisions > div') })
  if (process.env.CDL_SCREENSHOTS) {
    await page.setViewportSize({ width: 1440, height: 1080 })
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: '../dist/recovery-debrief.png', animations: 'disabled' })
    await page.setViewportSize({ width: 1280, height: 860 })
  }
  const download = page.waitForEvent('download')
  await b('Download report').click()
  expect(JSON.parse(readFileSync(await (await download).path(), 'utf8')).report.score).toBe(100)
  await b('Review recovery').click()
  await b('Remove ' + original.version).click()
  await expect(page.getByRole('dialog')).toContainText('is an original')
  await b('Cancel').click()
  await expect(b('Remove ' + original.version)).toBeVisible()
  await b('Remove ' + original.version).click()
  await b('Remove version').click()
  await b('Check recovery').click()
  await expect(page.locator('.rr-result')).toContainText('80 / 100')
  await expect(page.locator('.rr-loss')).toContainText('Evidence intact')
  await expect(page.locator('.rr-loss .rr-points')).toHaveText('20 → 0 pts')
  await expect(page.locator('.rr-lessons')).toContainText('Dispatch can read the approved register')
  await expect(page.locator('.rr-lessons')).toContainText(original.version)
  await expect(page.locator('.rr-lessons')).toContainText('Compare saved reports')
  await b('Restart lab').click()
  await b('Start new attempt').click()
  await expect(page.getByRole('heading', { name: 'The Last Approved Register' })).toBeVisible()
  expect(errors).toEqual([])
})

test('Live recovery routes edits to the bucket and shows cleanup separately', async ({ page }) => {
  const env = {
    bucket: 'cdl-s3003-000000000000-0123456789abcdef',
    account: '000000000000',
    phase: 'ready',
    region: 'ap-northeast-2',
  }
  await page.route('**/api/recovery', async (route) => {
    const data = await (await route.fetch()).json()
    const versions = data.versions.map((v: { ref: string }) => ({
      ...v,
      version: v.ref + 'ABcD_0123456789.abcdef0123456789',
    }))
    await route.fulfill({ json: { ...data, mode: 'aws', env, choice: 'r01', versions } })
  })
  await page.goto('/s3-003')
  await page.getByRole('button', { name: 'Recovery', exact: true }).click()
  await page.getByRole('button', { name: 'Practice guide' }).click()
  const help = page.getByRole('dialog', { name: 'S3 recovery guide' })
  await expect(help).toContainText('training bucket')
  await expect(help).toContainText('End lab')
  await expect(help).not.toContainText('Copy as current')
  await expect(help).not.toContainText('Try a sample copy')
  await page.keyboard.press('Escape')
  const bucketLink = page.getByRole('link', { name: 'Open S3 versions', exact: true })
  await expect(bucketLink).toHaveAttribute(
    'href',
    'https://s3.console.aws.amazon.com/s3/buckets/' +
      env.bucket +
      '?region=' +
      env.region +
      '&bucketType=general&showversions=true',
  )
  await expect(bucketLink).toHaveAttribute('target', '_blank')
  const guide = page.locator('.rr-guide')
  await expect(guide).toContainText('CDL-IAM001-Login')
  await expect(guide).toContainText('Never select root')
  await expect(guide).toContainText('CDL-S3003-Restorer/…')
  await expect(guide).toContainText('Upload → Add files')
  await expect(guide.locator('.rr-selected')).toHaveCount(1)
  const id = 'r01ABcD_0123456789.abcdef0123456789'
  await expect(guide.locator('.rr-selected code')).toHaveText(id)
  await page.evaluate(() => {
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: {
        writeText(text: string) {
          document.body.dataset.copied = text
        },
      },
    })
  })
  await page.getByRole('button', { name: 'Copy version ID for r01' }).click()
  await expect(page.locator('body')).toHaveAttribute('data-copied', id)
  await expect(guide.getByText('Copied', { exact: true })).toBeVisible()
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', { value: undefined }) && true)
  await page.getByRole('button', { name: 'Copy version ID for r02' }).click()
  await expect(guide.getByText(/copy it manually/)).toBeVisible()
  await guide.getByText('Download did not start?').click()
  await expect(guide.getByText('Actions → Download as')).toBeVisible()
  await guide.getByText('Seeing a permissions error?').click()
  await expect(guide.getByText('GetBucketOwnershipControls')).toBeVisible()
  await expect(guide.getByText('GetEncryptionConfiguration')).toBeVisible()
  await expect(guide.getByText('GetBucketDefaultStorageClass')).toBeVisible()
  await expect(guide.getByText('GetBucketObjectLockConfiguration')).toBeVisible()
  await expect(guide).toContainText('작업 → 다운로드 형식')
  await expect(guide).toContainText('업로드 → 파일 추가')
  await expect(guide).toContainText('비용 및 사용량')
  const localCheck = guide.getByLabel('Check downloaded register')
  const data: Session = await (await page.request.get('/api/recovery')).json()
  const source = data.versions.find((v) => v.ref === 'r01')!.content
  const bytes = Buffer.from(JSON.stringify(source, null, 2) + '\n')
  const posts: string[] = []
  page.on('request', (req) => {
    if (req.method() === 'POST') posts.push(req.url())
  })
  const chooseFile = (name: string, buffer: Buffer) =>
    localCheck.setInputFiles({ name, mimeType: 'application/json', buffer })
  await chooseFile('register (1).json', bytes)
  await expect(guide.getByText(/Expected register.json/)).toBeVisible()
  await expect(guide.getByText(/No new download needed/)).toBeVisible()
  await expect(guide.getByText(/Ctrl\+J/)).toBeVisible()
  await expect(guide.getByText(/Expected for r01/)).toContainText(bytes.length + ' bytes')
  await expect(guide.getByText(/two minutes or longer/)).toBeVisible()
  await guide.getByText('Resume after a session expires').click()
  await expect(guide.getByText(/fresh session list/)).toBeVisible()
  const save = guide.getByRole('button', { name: 'Save as register.json' })
  await page.evaluate(() =>
    Object.defineProperty(window, 'showSaveFilePicker', { configurable: true, value: undefined }),
  )
  const copied = page.waitForEvent('download')
  await save.click()
  const copy = await copied
  expect(copy.suggestedFilename()).toBe('register.json')
  expect(readFileSync(await copy.path())).toEqual(bytes)
  await page.evaluate(() => {
    let saved = new Blob()
    Object.defineProperty(window, 'showSaveFilePicker', {
      configurable: true,
      value: async ({ suggestedName }: { suggestedName: string }) => ({
        name: suggestedName,
        getFile: async () => saved,
        createWritable: async () => ({
          write: async (file: File) => {
            saved = file
          },
          close: async () => {},
        }),
      }),
    })
  })
  await save.click()
  await expect(guide.getByText(/Saved and verified/)).toBeVisible()
  if (process.env.CDL_SCREENSHOTS)
    await page.locator('.rr-precheck').screenshot({ path: '../dist/saved-copy.png' })
  await save.click()
  await expect(guide.getByText(/No file contents were written/)).toBeVisible()
  await chooseFile('register (1).json', Buffer.alloc(bytes.length))
  await expect(guide.getByText(/Contents differ from r01/)).toBeVisible()
  await expect(save).toHaveCount(0)
  await chooseFile('register.json', Buffer.alloc(bytes.length))
  await expect(guide.getByText(/Contents differ from r01/)).toBeVisible()
  await chooseFile('register.json', bytes)
  await expect(guide.getByText(/Name and contents match your selection/)).toBeVisible()
  expect(posts).toEqual([])
  for (const width of [320, 390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 860 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (process.env.CDL_SCREENSHOTS && [390, 1440].includes(width))
      await page.screenshot({
        path: '../dist/guide-' + width + '.png',
        fullPage: true,
        animations: 'disabled',
      })
  }
  await expect(page.getByRole('link', { name: 'Switch role' })).toHaveAttribute('href', /CDL-S3003-Restorer/)
  await expect(page.getByText('Copy as current')).toHaveCount(0)
  await page.getByRole('button', { name: 'End S3 lab' }).click()
  await expect(page.getByRole('dialog')).toContainText(env.bucket)
  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect(page.getByRole('button', { name: 'Restart lab' })).toBeDisabled()
})

test('Debrief refresh keeps the grade and ending the lab requires confirmation', async ({ page }) => {
  const calls: string[] = []
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const base: Session = await (await page.request.get('/api/recovery')).json()
  const approved = base.versions.find((v) => JSON.stringify(v.content) === JSON.stringify(base.receipt))!
  const checked = '2026-01-02T00:00:00Z'
  const report = {
    checked,
    score: 100,
    passed: true,
    current: 'upload-id',
    versions: 4,
    markers: 0,
    checks: [],
  }
  const history = [
    { checked, score: 50 },
    { checked, score: 100 },
  ]
  const env = {
    phase: 'ready',
    region: 'ap-northeast-2',
    account: '000000000000',
    bucket: 'cdl-s3003-000000000000-0123456789abcdef',
  }
  const observation = {
    observed: checked,
    current: 'upload-id',
    markers: 0,
    intact: ['r01', 'r02', 'r03'],
    statusIntact: true,
    versioning: true,
    timeline: [
      ...base.versions.map((v: { version: string; ref: string }) => ({
        id: v.version,
        original: v.ref,
        matches: v.ref,
        modified: null,
      })),
      { id: 'upload-id', original: null, matches: approved.ref, modified: checked },
    ],
  }
  await page.route('**/api/recovery', async (route) => {
    const json = {
      ...base,
      mode: 'aws',
      env,
      report,
      history,
      observation: undefined as typeof observation | undefined,
    }
    if (route.request().method() === 'POST') {
      const { action, value } = route.request().postDataJSON()
      calls.push(action)
      if (action === 'refresh') json.observation = observation
      if (action === 'end' && value === 'confirm') {
        Object.assign(env, { phase: 'deleted', ended: checked, cleanup: { versions: 5, markers: 0 } })
      }
    }
    await route.fulfill({ json })
  })
  await page.goto('/s3-003')
  await page.getByRole('button', { name: /^Debrief/ }).click()
  await expect(page.locator('.rr-score-change')).toContainText('50 → 100 (+50)')
  await expect(page.locator('.rr-legacy')).toBeVisible()
  await expect(page.locator('.dock .primary')).toHaveText('End lab and save report')
  await button('End lab and save report').click()
  await expect(page.getByRole('dialog').getByRole('checkbox')).toBeChecked()
  await button('Cancel').click()
  await expect(button('Open recovery guide')).toHaveCount(0)
  await expect(button('Check recovery')).toHaveCount(0)
  const saved = page.waitForEvent('download')
  await button('Download grade only').click()
  const download = await saved
  expect(download.suggestedFilename()).toMatch(/^s3-003-aws-89abcdef-a\d+-g2-20260102T000000Z\.json$/)
  await expect(page.getByText(/Download requested/)).toContainText(download.suggestedFilename())
  expect(JSON.parse(readFileSync(await download.path(), 'utf8')).history).toEqual(history)
  await expect(page.locator('.rr-change')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Reopen S3 versions' })).toHaveAttribute(
    'href',
    /showversions=true/,
  )
  await button('Refresh AWS state').click()
  await expect(page.locator('.rr-track li')).toHaveCount(4)
  await expect(page.locator('.rr-latest')).toContainText('Matches ' + approved.ref)
  if (process.env.CDL_SCREENSHOTS) await page.locator('.rr-review').screenshot({ path: '../dist/after.png' })
  await page.setViewportSize({ width: 320, height: 850 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  observation.current = 'unknown-id'
  await button('Refresh AWS state').click()
  await expect(page.getByRole('alert')).toContainText('differs from the graded snapshot')
  await expect(page.getByRole('main')).toHaveAccessibleDescription(
    'Earlier AWS score 100 out of 100. Bucket changed. Recheck needed.',
  )
  await expect(button('Check recovery')).toBeVisible()
  await expect(page.locator('.rr-review')).toContainText('does not exactly match')
  await button('End S3 lab').click()
  await expect(page.getByRole('dialog')).toContainText(env.bucket)
  await button('Cancel').click()
  expect(calls).toEqual(['refresh', 'refresh'])
  await button('End S3 lab').click()
  await expect(page.getByRole('dialog').getByRole('checkbox')).not.toBeChecked()
  await button('Delete training bucket').click()
  await expect(page.getByText(/Training bucket removed/)).toBeVisible()
  await expect(page.locator('.rr-closed')).toContainText('5 object versions')
  await expect(page.locator('.rr-closed')).toContainText(env.bucket)
  if (process.env.CDL_SCREENSHOTS) await page.locator('.rr-closed').screenshot({ path: '../dist/closed.png' })
  const closed = page.waitForEvent('download')
  await button('Download report').click()
  const receipt = await closed
  expect(receipt.suggestedFilename()).toMatch(/-closed\.json$/)
  expect(JSON.parse(readFileSync(await receipt.path(), 'utf8')).cleanup).toEqual({
    bucket: env.bucket,
    region: env.region,
    ended: checked,
    versions: 5,
    markers: 0,
  })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await expect(button('Refresh AWS state')).toHaveCount(0)
  await expect(page.locator('.rr-result')).toContainText('100 / 100')
  await expect(page.getByText('Check history · 50 → 100')).toBeVisible()
  expect(calls).toEqual(['refresh', 'refresh', 'end'])
})

test('Only confirmed, successful cleanup exports a combined report once', async ({ page }) => {
  const base: Session = await (await page.request.get('/api/recovery')).json()
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const checked = '2026-01-01T01:00:00Z'
  const report = { checked, score: 100, passed: true, current: 'upload', versions: 4, markers: 0, checks: [] }
  const env: Session['env'] = { phase: 'ready', region: 'ap-northeast-2', bucket: 'sample-12345678' }
  let requests = 0
  const downloads: string[] = []
  page.on('download', (d) => downloads.push(d.suggestedFilename()))
  await page.route('**/api/recovery', async (route) => {
    if (route.request().method() === 'POST') {
      expect(route.request().postDataJSON()).toMatchObject({ action: 'end', value: 'confirm' })
      if (++requests === 1) {
        env.phase = 'attention'
        env.message = 'Cleanup interrupted'
      } else {
        env.phase = 'deleted'
        delete env.message
        env.ended = '2026-01-01T02:00:00Z'
        env.cleanup = { versions: 5, markers: 0 }
      }
    }
    await route.fulfill({
      json: { ...base, mode: 'aws', observation: undefined, env, report, history: [{ score: 100, checked }] },
    })
  })
  await page.goto('/s3-003')
  await page.getByRole('button', { name: /^Debrief/ }).click()
  await button('End lab and save report').click()
  await button('Cancel').click()
  expect(requests).toBe(0)
  await button('End lab and save report').click()
  await button('Delete bucket and download').click()
  await expect(page.getByText('Cleanup interrupted')).toBeVisible()
  expect(downloads).toEqual([])
  await button('End S3 lab').click()
  const file = page.waitForEvent('download')
  await button('Delete bucket and download').click()
  const result = await file
  const data = JSON.parse(readFileSync(await result.path(), 'utf8'))
  expect(data.report).toEqual(report)
  expect(data.cleanup).toMatchObject({ ended: env.ended, bucket: env.bucket, versions: 5, markers: 0 })
  expect(result.suggestedFilename()).toMatch(/20260101T020000Z-closed\.json$/)
  await expect(page.locator('.rr-export-status')).toContainText(result.suggestedFilename())
  await expect(page.locator('.rr-closed')).toBeVisible()
  if (process.env.CDL_SCREENSHOTS) await page.screenshot({ path: '../dist/combined-report.png' })
  await page.reload()
  await expect(button('Download report')).toBeVisible()
  expect(downloads).toEqual([result.suggestedFilename()])
  expect(requests).toBe(2)
})

test('A matching upload prompts a new check without overwriting the last score', async ({ page }) => {
  const base: Session = await (await page.request.get('/api/recovery')).json()
  const source = base.versions.find((v) => JSON.stringify(v.content) === JSON.stringify(base.receipt))!
  const checked = '2026-01-02T00:00:00Z'
  const report = { checked, score: 50, passed: false, current: 'old', versions: 3, markers: 0, checks: [] }
  const observation = {
    observed: checked,
    current: 'new',
    markers: 0,
    intact: ['r01', 'r02', 'r03'],
    statusIntact: true,
    versioning: true,
    timeline: [{ id: 'new', original: null, matches: source.ref, modified: checked }],
  }
  const calls: string[] = []
  await page.route('**/api/recovery', async (route) => {
    const action = route.request().postDataJSON()?.action
    if (action) calls.push(action)
    await route.fulfill({
      json: {
        ...base,
        mode: 'aws',
        env: { phase: 'ready', bucket: 'example', region: 'ap-northeast-2' },
        report,
        observation: action === 'refresh' ? observation : undefined,
        history: [{ score: 50, checked }],
      },
    })
  })
  await page.goto('/s3-003')
  await page.getByRole('button', { name: 'Recovery', exact: true }).click()
  const refresh = page.getByRole('button', { name: 'Refresh AWS state' })
  await refresh.click()
  await expect(page.locator('.rr-recheck')).toContainText('New upload matches ' + source.ref)
  await expect(page.locator('.rr-recheck')).toContainText('Last grade · 50/100')
  if (process.env.CDL_SCREENSHOTS)
    await page.locator('.rr-recheck').screenshot({ path: '../dist/recheck.png' })
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.locator('.dock')).toContainText('Check recovery')
  observation.statusIntact = false
  await refresh.click()
  await expect(page.locator('.rr-recheck')).toHaveCount(0)
  await expect(page.getByRole('alert')).toBeVisible()
  expect(calls).toEqual(['refresh', 'refresh'])
})

test('Verify both role sessions and confirm the account before starting the bucket', async ({ page }) => {
  const account = '000000000000'
  const region = 'ap-northeast-2'
  const calls: string[] = []
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.route('**/api/recovery', async (route) => {
    const req = route.request()
    const base = await (await route.fetch({ method: 'GET', postData: '' })).json()
    const json = { ...base, mode: 'aws', env: { phase: 'idle', region } }
    if (req.method() === 'POST') {
      const { action, value } = req.postDataJSON()
      calls.push(action)
      if (calls.length === 1)
        return route.fulfill({ status: 400, json: { error: 'Cannot assume CDL-S3003-Operator.' } })
      if (action === 'preflight') json.verifiedAccount = account
      if (action === 'deploy') {
        expect(value).toBe('confirm:' + account)
        json.env = { region, phase: 'warming', readyAt: Date.now() / 1000 + 900 }
      }
    }
    await route.fulfill({ json })
  })
  await page.goto('/s3-003')
  await expect(page.getByText('Start the 15-minute setup')).toBeVisible()
  expect(calls).toEqual([])
  await expect(button('Start S3 lab')).toHaveCount(0)
  await button('Check AWS access').click()
  await expect(page.getByRole('alert')).toContainText('CDL-S3003-Operator')
  await button('Check AWS access').click()
  await button('Start S3 lab').click()
  await expect(page.getByRole('dialog')).toContainText(account)
  await expect(page.getByRole('dialog')).toContainText(region)
  await button('Create bucket').click()
  await expect(page.getByRole('button', { name: /Versioning setup/ })).toBeDisabled()
  await button('Review evidence').click()
  await expect(page.getByRole('button', { name: /Versioning setup/ })).toBeDisabled()
  await button('Open recovery').click()
  await expect(page.getByRole('button', { name: /Versioning setup/ })).toBeDisabled()
  expect(calls).toEqual(['preflight', 'preflight', 'deploy'])
})

test('Versioning wait follows the learner and never seeds records automatically', async ({ page }) => {
  const start = new Date('2026-01-01T00:00:00Z')
  await page.clock.install({ time: start })
  const calls: string[] = []
  await page.route('**/api/recovery', async (route) => {
    const data = await (await route.fetch({ method: 'GET', postData: '' })).json()
    const env = {
      phase: 'warming',
      region: 'ap-northeast-2',
      readyAt: start.getTime() / 1000 + 900,
      bucket: 'cdl-s3003-000000000000-0123456789abcdef',
      account: '000000000000',
    }
    if (route.request().method() === 'POST') {
      const { action, value } = route.request().postDataJSON()
      calls.push(action + '-' + value)
      env.phase = 'ready'
    }
    await route.fulfill({ json: { ...data, env, mode: 'aws', report: null, history: [] } })
  })
  await page.setViewportSize({ width: 320, height: 800 })
  await page.goto('/s3-003')
  await expect(page.getByRole('button', { name: /Versioning setup/ })).toBeDisabled()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.getByRole('button', { name: 'Review evidence' }).click()
  await page.getByRole('button', { name: 'Prepare console access' }).click()
  await expect(page.getByRole('link', { name: 'Switch role' })).toHaveAttribute(
    'href',
    /account=000000000000&roleName=CDL-S3003-Restorer/,
  )
  await expect(page.getByRole('link', { name: /S3 versions/ })).toHaveCount(0)
  await expect(page.getByText(/Skip that widget/)).toBeVisible()
  await expect(page.getByText(/Skip the switch/)).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.clock.fastForward(901000)
  const seed = page.getByRole('button', { name: 'Prepare training records' })
  await expect(seed).toBeEnabled()
  await expect(page.locator('.dock')).toContainText('Prepare training records')
  await expect(page.getByText(/when the timer finishes/)).toHaveCount(0)
  await expect(page.getByText('Versioning wait complete')).toBeVisible()
  await expect(page.getByText(/role may have expired/)).toBeVisible()
  await page.getByRole('button', { name: 'Review evidence' }).click()
  await expect(seed).toBeEnabled()
  expect(calls).toEqual([])
  await seed.click()
  await page.getByRole('button', { name: 'Open recovery guide' }).click()
  await expect(page.getByText('Choose a source in Evidence before downloading.')).toBeVisible()
  expect(calls).toEqual(['seed-confirm'])
})
