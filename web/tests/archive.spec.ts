import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { spawnSync } from 'node:child_process'
import { withTemporaryLab } from './reopen'

test('A local debrief compares its previous answers in place, even when totals are equal', async ({ page: parent }) => {
  await withTemporaryLab(parent, { practice: true }, async (page, origin) => {
    const dashboard = async () => (await page.request.get(origin + '/api/dashboard')).json()
    const initial = await dashboard()
    const calls: string[] = []
    page.on('request', request => {
      if (request.method() === 'POST') calls.push(new URL(request.url()).pathname)
    })
    const toggle = page.getByText('Compare with previous check', { exact: true })
    const result = page.getByRole('region', { name: 'Comparison results' })
    for (const [id, evidence, revisions] of [
      ['iam-001', 'Grants', '1 → 2'],
      ['s3-003', 'Dispatch reader', '4 → 6'],
      ['trail-001', 'Verification batch', '1 → 2'],
      ['kms-001', 'Incremental restore', '1 → 2'],
    ]) {
      await page.setViewportSize({ width: 1280, height: 810 })
      await page.goto(origin + '/' + id)
      await page.locator('nav').getByRole('button', { name: /^Debrief/ }).click()
      await expect(toggle).toBeVisible()
      await expect(result).toHaveCount(0)
      expect(calls).toEqual([])
      await page.setViewportSize({ width: 320, height: 640 })
      if (id === 'iam-001') {
        await page.route('**/api/history', async route => {
          const response = await route.fetch()
          const data = await response.json()
          await route.fulfill({ response, json: { ...data, after: 100 } })
        }, { times: 1 })
        await toggle.press('Enter')
        await expect(page.getByRole('alert')).toContainText('does not match this debrief')
        await expect(result).toHaveCount(0)
        expect(calls.splice(0)).toEqual(['/api/history'])
        await page.getByRole('button', { name: 'Retry comparison' }).click()
      } else {
        await toggle.press('Enter')
        await expect(toggle).toBeFocused()
      }
      await expect(result).toContainText('Same total')
      await expect(result).toContainText('Revisions ' + revisions)
      await expect(result).toContainText(evidence)
      await expect(result.getByRole('table', { name: 'Submitted changes' })).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
      await page.emulateMedia({ media: 'print' })
      await expect(result).toBeHidden()
      await page.emulateMedia({ media: 'screen' })
      await toggle.press('Enter')
      await expect(result).toHaveCount(0)
      expect(calls.splice(0)).toEqual(['/api/history'])
    }
    expect(await dashboard()).toEqual(initial)
  })
})

test('Progress downloads describe the visible saved checks without including answers', async ({ page: parent }) => {
  await withTemporaryLab(parent, { practice: true }, async (page, origin) => {
    const dashboard = async () => (await page.request.get(origin + '/api/dashboard')).json()
    const before = await dashboard()
    await page.goto(origin)
    await expect(page.getByRole('button', { name: 'Download demo reports' })).toHaveCount(0)
    const save = page.getByRole('button', { name: 'Download progress' })
    for (const width of [1280, 320]) {
      await page.setViewportSize({ width, height: 640 })
      await save.scrollIntoViewIfNeeded()
      await expect(save).toBeInViewport({ ratio: 1 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    }

    const downloads: string[] = []
    page.on('download', item => downloads.push(item.suggestedFilename()))
    for (const change of ['revision', 'score', 'recheck', 'kms']) {
      await page.route('**/api/progress', async route => {
        const response = await route.fetch()
        const snapshot = await response.json()
        if (change === 'revision') snapshot.positions['iam-001'][1]++
        if (change === 'score') snapshot.grades['s3-003'] = 100
        if (change === 'recheck') snapshot.grades['trail-001'] = 'recheck_needed'
        if (change === 'kms') snapshot.positions['kms-001'][1]++
        await route.fulfill({ response, json: snapshot })
      }, { times: 1 })
      const refreshed = page.waitForResponse(r => r.url() === origin + '/api/dashboard')
      await save.click()
      await refreshed
      await expect(page.getByRole('alert')).toContainText('Saved progress changed')
      expect(downloads).toHaveLength(0)
    }

    const [file] = await Promise.all([page.waitForEvent('download'), save.click()])
    expect(downloads).toEqual([expect.stringMatching(/^bluedamlab-progress-\d{8}T\d{6}Z\.html$/)])
    const html = await readFile(await file.path(), 'utf8')
    for (const score of [80, 60, 50, 85]) expect(html).toContain(score + '/100')
    expect(html).toContain('Browser backups are excluded')
    expect(html).not.toMatch(/<script|https?:|EV-004|access-desk|local-copy-|KR-\d+|alias\/training-|Kind=backup/i)
    await expect(page.getByText('Saved progress changed')).toHaveCount(0)
    expect(await dashboard()).toEqual(before)
  })
})

test('An earlier IAM verification is distinct from reproducible local grades', async ({ page: parent }) => {
  await withTemporaryLab(parent, { practice: true, previousVerification: true }, async (page, origin) => {
    await page.setViewportSize({ width: 320, height: 650 })
    await page.goto(origin)
    const card = page.locator('.incident-entry.iam')
    await expect(card).toContainText('Review AWS check')
    await expect(card).toContainText('Previous AWS check · complete')
    await expect(card).not.toContainText('Last grade')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
    const [file] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button', { name: 'Download progress' }).click(),
    ])
    const html = await readFile(await file.path(), 'utf8')
    expect(html).toContain('AWS check')
    expect(html).toContain('60/100')
    expect(html).not.toMatch(/80\/100|private-stack|private-region/)
  })
})

test('Saved practice recovers earlier checks without replacing the new attempt', async ({ page: parent }) => {
  await withTemporaryLab(parent, { practice: true }, async (page, origin) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const dashboard = async () => (await page.request.get(origin + '/api/dashboard')).json()
    const checks = { 's3-003': 60, 'iam-001': 80, 'trail-001': 50, 'kms-001': 85 }
    const incidents = Object.keys(checks)
    for (const id of incidents) {
      await page.goto(origin + '/' + id)
      await button('Restart lab').click()
      await expect(page.getByRole('dialog')).toContainText('Workspace history')
      const done = page.waitForResponse(r => r.request().method() === 'POST')
      await button('Start new attempt').click()
      expect((await done).ok()).toBe(true)
      await expect(page.getByRole('dialog')).toBeHidden()
    }

    const active = await dashboard()
    for (const id of ['s3', 'iam', 'trail', 'kms']) {
      expect(active[id]).toMatchObject({ attempt: 2, revision: 0, score: null, edited: false })
    }
    const writes: string[] = []
    page.on('request', r => {
      if (r.method() === 'POST' && !r.url().endsWith('/api/history')) writes.push(r.url())
    })
    await page.setViewportSize({ width: 320, height: 670 })
    await page.goto(origin)
    await button('Compare saved reports').click()
    await button('Workspace history').click()
    const incident = page.getByRole('combobox', { name: 'Incident', exact: true })
    const attempt = page.getByRole('combobox', { name: 'Saved attempt' })
    const history = page.locator('.pair-history')
    const result = page.locator('.pair-result')
    for (const [id, score] of Object.entries(checks)) {
      await incident.selectOption(id)
      await expect(attempt).toHaveValue('2')
      await expect(history).toContainText('No checks available')
      await expect(result).toHaveCount(0)
      await attempt.selectOption('1')
      await expect(history).toContainText('Your current attempt 2 stays unchanged')
      await expect(history).not.toContainText('newer edits')
      await page.getByRole('button', { name: /Explain grade · Earlier check/ }).press('Enter')
      await expect(result).toContainText('Workspace history · Attempt 1')
      await expect(result).toContainText('Replayed score · ' + score + '/100')
      await expect(result).toContainText('Review first')
      const details = history.getByText('Try this repair again')
      await details.click()
      await expect(history.locator('code')).toContainText('demo --from-report')
      await details.click()
      if (id === 's3-003') {
        // The workspace was restored under the same attempt and revision.
        await page.route('**/api/history', async route => {
          const payload = route.request().postDataJSON()
          payload.listed[0].checked = '2002-04-01 12:00:00'
          const response = await route.fetch({ postData: payload })
          await route.fulfill({ response })
        }, { times: 1 })
        await button('Compare grades').click()
        await expect(page.getByRole('alert')).toContainText('Refresh the list before comparing')
        await expect(result).toHaveCount(0)
        await button('Refresh list').click()
      }
      await button('Compare grades').click()
      await expect(result).toContainText('Earlier · Attempt 1')
      await expect(result).toContainText('Same total')
      await incident.selectOption(id)
      await attempt.selectOption('1')
      await expect(result).toContainText('Earlier · Attempt 1')
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
      const [file] = await Promise.all([
        page.waitForEvent('download'),
        page.getByRole('button', { name: /Download replay copy · Later check/ }).press('Enter'),
      ])
      const path = await file.path()
      const copy = JSON.parse(await readFile(path, 'utf8'))
      expect(file.suggestedFilename()).toBe(id + '-local-replay-a1-r' + copy.revision + '-score' + score + '.json')
      expect(copy).toMatchObject({ scenario: id, attempt: 1, report: { score } })
      const cli = spawnSync('python', ['-E', '-S', '-B', '../lab.py', 'review', path, '--compare', '--json'],
        { encoding: 'utf8', windowsHide: true })
      expect(cli.status, cli.stderr).toBe(1)
      expect(JSON.parse(cli.stdout).comparison.matches).toBe(true)
      await attempt.selectOption('2')
      await expect(result).toHaveCount(0)
      await expect(history).toContainText('No checks available')
      await expect(button('Compare grades')).toHaveCount(0)
    }
    expect(writes).toEqual([])
    expect(await dashboard()).toEqual(active)
  })
})

test('One verified check can be explained and printed directly from workspace history', async ({ page: parent }) => {
  await withTemporaryLab(parent, { practice: true, single: true }, async (page, origin) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const before = await (await page.request.get(origin + '/api/dashboard')).json()
    const requests: string[] = []
    const downloads: string[] = []
    page.on('request', request => {
      if (request.method() === 'POST') requests.push(new URL(request.url()).pathname)
    })
    page.on('download', item => downloads.push(item.suggestedFilename()))
    await page.setViewportSize({ width: 320, height: 640 })
    await page.goto(origin)
    await button('Compare saved reports').click()
    await button('Workspace history').click()
    const incident = page.getByRole('combobox', { name: 'Incident', exact: true })
    const explain = page.getByRole('button', { name: /Explain grade · Saved check/ })
    const review = page.getByRole('region', { name: 'Report review' })
    for (const [id, state] of [
      ['s3-003', before.s3], ['iam-001', before.iam], ['trail-001', before.trail], ['kms-001', before.kms],
    ] as const) {
      const { revision, score } = state
      await incident.selectOption(id)
      await expect(review).toHaveCount(0)
      await expect(page.locator('.pair-history')).toContainText('One check available')
      await expect(button('Compare grades')).toHaveCount(0)
      await explain.press('Enter')
      await expect(review).toBeFocused()
      await expect(review).toContainText(id.toUpperCase())
      await expect(review).toContainText('Workspace history · Attempt 1 · Revision ' + revision)
      await expect(review).toContainText('Replayed score · ' + score + '/100')
      await expect(review).toContainText('Review first')
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
      await page.emulateMedia({ media: 'print' })
      await expect(review.locator('.pair-revisions')).toBeVisible()
      await expect(explain).toBeHidden()
      await page.emulateMedia({ media: 'screen' })
    }
    await page.route('**/api/history', async route => {
      const response = await route.fetch()
      const data = await response.json()
      data.saved.checked = '2001-02-03 00:00:00'
      await route.fulfill({ response, json: data })
    }, { times: 1 })
    await explain.click()
    await expect(page.getByRole('alert')).toContainText('Refresh the list before reviewing')
    await expect(review).toHaveCount(0)
    expect(requests.every(url => url === '/api/history')).toBeTruthy()
    expect(downloads).toEqual([])
    expect(await (await page.request.get(origin + '/api/dashboard')).json()).toEqual(before)
  })
})

test('A single saved grade explains the repair and identifies disputed scores without editing progress', async ({ page: parent }) => {
  await withTemporaryLab(parent, { practice: true }, async (page, origin) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const before = await (await page.request.get(origin + '/api/dashboard')).json()
    const result = page.getByRole('region', { name: 'Report review' })
    const earlier = page.getByLabel('Baseline report')
    const later = page.getByLabel('Current report')
    const calls: string[] = []
    page.on('request', r => {
      if (r.method() === 'POST') calls.push(new URL(r.url()).pathname)
    })
    await page.setViewportSize({ width: 320, height: 720 })
    await page.goto(origin)
    await button('Compare saved reports').click()
    for (const [incident, score, evidence, count] of [
      ['iam-001', 80, 'Granted by access-desk', 5],
      ['s3-003', 60, 'Differs from receipt in dock, seal', 7],
      ['trail-001', 50, 'Intake / PutObject', 8],
      ['kms-001', 85, 'Incorrect context (missing Part=3)', 8],
    ] as const) {
      await button('Workspace history').click()
      await page.getByRole('combobox', { name: 'Incident', exact: true }).selectOption(incident)
      const [file] = await Promise.all([
        page.waitForEvent('download'),
        page.getByRole('button', { name: /Download replay copy · Later check/ }).click(),
      ])
      await button('Downloaded files').click()
      const path = await file.path()
      const field = incident === 's3-003' ? later : earlier
      await field.setInputFiles(path)
      await button('Review report').press('Enter')
      await expect(result).toBeFocused()
      await expect(result).toContainText('Saved grade matches replay')
      await expect(result).toContainText('Replayed score · ' + score + '/100')
      await expect(result).toContainText(evidence)
      await expect(result.getByRole('term')).toHaveCount(count)
      await result.getByText('Try another repair').click()
      await expect(result).toContainText('demo --from-report')
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
      await expect(button('Print review')).toBeVisible()
      await page.emulateMedia({ media: 'print' })
      await expect(result.getByRole('heading', { name: /Local report review/ })).toBeVisible()
      await expect(field).toBeHidden()
      await page.emulateMedia({ media: 'screen' })
      const altered = JSON.parse(await readFile(path, 'utf8'))
      altered.report.score = 100
      await field.setInputFiles({ name: 'changed.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(altered)) })
      await expect(result).toHaveCount(0)
      await button('Review report').click()
      await expect(result).toContainText('Saved grade differs from replay')
      await expect(result).toContainText('Different fields · score')
      await expect(result).toContainText('Replayed score · ' + score + '/100')
      await expect(result).not.toContainText('100/100')
      await expect(result.getByText('Try another repair')).toHaveCount(0)
      await button('Clear files').click()
      await expect(earlier).toBeFocused()
      await expect(result).toHaveCount(0)
      await expect(button('Compare grades')).toBeVisible()
    }
    expect(calls.filter(p => p !== '/api/history')).toEqual(Array(8).fill('/api/review'))
    expect(await (await page.request.get(origin + '/api/dashboard')).json()).toEqual(before)
  })
})
