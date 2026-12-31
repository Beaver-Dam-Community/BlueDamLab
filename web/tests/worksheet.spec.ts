import { expect, test, type Locator, type Page } from '@playwright/test'
import { guideImage, guideHandout, guideReports } from './guide'
import { withTemporaryLab } from './reopen'
import { spawnSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

async function repairB(page: Page, id: string) {
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  if (id === 's3-003') {
    await button('Review recovery').click()
    await button('Copy local-r01 as current').click()
    await button('Check recovery').click()
  } else if (id === 'iam-001') {
    await button('Review policy').click()
    await page.getByRole('checkbox', { name: 'Release operator / access-desk' }).uncheck()
    await button('Validate changes').click()
  } else if (id === 'kms-001') {
    await button('Review grants').click()
    await page.getByRole('radio', { name: /Subset/ }).check()
    await button('Check grants').click()
  } else {
    expect(id).toBe('trail-001')
    await button('Review selectors').click()
    const prefix = page.getByRole('textbox', { name: 'Object ARN starts with' })
    await prefix.fill((await prefix.inputValue()).replace('east/signed/', ''))
    await button('Check coverage').click()
  }
}

test('A handoff separates verified outcomes from guesses without submitting answers', async ({ page: parent }) => {
  await withTemporaryLab(parent, { worksheet: true }, async (page, origin) => {
    const posts: string[] = []
    page.on('request', request => {
      if (request.method() === 'POST') posts.push(request.url())
    })
    const tasks = [
      { id: 's3-003', api: 'recovery', correct: [1, 0, 2], evidence: ['local-copy-3', 'EV-004', '08:46:00'] },
      { id: 'iam-001', api: 'incident', correct: [0, 2, 1], evidence: ['release-desk', 'two rostered roles', 'access-desk'] },
      { id: 'trail-001', api: 'trail', correct: [2, 1, 0], evidence: ['EV-103', 'EV-144', 'EV-145'] },
      { id: 'kms-001', api: 'kms', correct: [0, 1, 2], evidence: ['opened with Part=', 'was denied', 'why the caller omitted Part'] },
    ]
    for (const { id, api, correct, evidence } of tasks) {
      const snapshot = async () => {
        const { observation, ...saved } = await (await page.request.get(origin + '/api/' + api)).json()
        return saved
      }
      await page.setViewportSize({ width: 1280, height: 720 })
      await page.goto(origin + '/' + id)
      await page.locator('nav').getByRole('button', { name: /Debrief/ }).click()
      const open = page.locator('.handoff-practice summary')
      await expect(open).toHaveCount(0)
      await repairB(page, id)
      await expect(page.getByRole('main')).toHaveAccessibleDescription('Local score 100 out of 100. Passed.')
      const saved = await snapshot()
      posts.length = 0
      await page.setViewportSize({ width: 320, height: 568 })
      await open.press('Enter')
      const review = page.getByRole('region', { name: 'Handoff practice' })
      const rows = review.getByRole('group')
      await expect(rows).toHaveCount(3)
      for (const [index, answer] of correct.entries()) {
        const options = rows.nth(index).getByRole('radio')
        const reason = rows.nth(index).getByRole('status')
        await options.nth((answer + 1) % 3).press('Space')
        await expect(reason).not.toContainText('Correct.')
        await expect(reason).toContainText(evidence[index])
        await expect(reason).toBeInViewport({ ratio: 1 })
        await options.nth(answer).press('Space')
        await expect(reason).toContainText('Correct.')
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
      await page.emulateMedia({ media: 'print' })
      await expect(review).toBeHidden()
      await page.emulateMedia({ media: 'screen' })
      expect(await snapshot()).toEqual(saved)
      expect(posts).toEqual([])
      await page.reload()
      await expect(open).toBeVisible()
      await expect(review).toBeHidden()
      await open.click()
      await expect(review.getByRole('radio', { checked: true })).toHaveCount(0)
    }
  })
})

test('The equal-score worksheet runs from the source folder without a server', async ({ page }) => {
  const external: string[] = []
  page.on('request', request => {
    if (!request.url().startsWith('file:')) external.push(request.url())
  })
  await page.goto(pathToFileURL(resolve('../docs/demo-comparisons.html')).href)
  const sections = page.getByRole('article')
  await expect(sections).toHaveCount(4)
  await expect(page.locator('nav img')).toHaveJSProperty('complete', true)
  expect(await page.locator('nav img').evaluate(img => (img as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
  await page.setViewportSize({ width: 1280, height: 720 })
  await expect(sections.first().getByRole('radio').last()).toBeInViewport({ ratio: 1 })
  await expect(sections.first().locator('summary')).toBeInViewport({ ratio: 1 })
  const scores = [60, 80, 50, 85]
  for (const [index, score] of scores.entries()) {
    const section = sections.nth(index)
    await expect(section).toContainText('Both scored ' + score + '/100')
    await expect(section.getByRole('table')).toBeVisible()
    await expect(section.locator('ol')).toBeHidden()
  }
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('summary:visible')).toHaveCount(0)
  await expect(page.locator('.response:visible')).toHaveCount(4)
  if (process.env.CDL_SCREENSHOTS) await page.pdf({ path: '../dist/questions.pdf', format: 'A4' })
  await page.emulateMedia({ media: 'screen' })
  for (const section of await sections.all()) {
    await section.locator('summary').press('Enter')
    await expect(section.locator('ol')).toBeVisible()
    await expect(section.getByRole('listitem')).toHaveCount(4)
  }
  for (const width of [1440, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (process.env.CDL_SCREENSHOTS && [1440, 320].includes(width)) {
      await page.evaluate(() => window.scrollTo(0, 0))
      await page.screenshot({ path: '../dist/worksheet-' + width + '.png', fullPage: width === 320 })
    }
  }
  await page.getByRole('link', { name: 'TRAIL-001' }).click()
  await expect(sections.nth(2).getByRole('heading').first()).toBeInViewport()
  await page.getByRole('link', { name: 'KMS-001' }).click()
  await expect(sections.last().getByRole('heading').first()).toBeInViewport()
  await page.setViewportSize({ width: 1100, height: 900 })
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('ol:visible')).toHaveCount(4)
  await expect(page.locator('.response:visible')).toHaveCount(0)
  if (process.env.CDL_SCREENSHOTS) await page.pdf({ path: '../dist/presenter.pdf', format: 'A4' })
  expect(external).toEqual([])
})

test.describe('Offline worksheet with scripts disabled', () => {
  test.use({ javaScriptEnabled: false })

  test('Predictions stay separate, wait for disclosure and never reach paper', async ({ page }) => {
    const target = pathToFileURL(resolve('../docs/demo-comparisons.html')).href
    const requests: string[] = []
    page.on('request', request => requests.push(request.url()))
    await page.setViewportSize({ width: 320, height: 568 })
    await page.goto(target)
    const initial = [...requests]
    const articles = page.getByRole('article')
    for (const [index, correct] of ['Seal', 'access-desk', 'Intake', 'Incremental restore'].entries()) {
      const article = articles.nth(index)
      const answer = article.getByRole('radio', { name: correct, exact: true })
      const verdict = article.locator('.verdict')
      await expect(article.getByRole('radio')).toHaveCount(3)
      await expect(article.getByRole('radio', { checked: true })).toHaveCount(0)
      await answer.press('Space')
      await expect(answer).toBeChecked()
      await expect(verdict).toBeHidden()
      await article.locator('summary').press('Enter')
      await expect(verdict.locator('.right')).toBeVisible()
      await expect(verdict.locator('.review')).toBeHidden()
      // Some browsers stop at the last radio instead of wrapping.
      await answer.press(index === 2 ? 'ArrowLeft' : 'ArrowRight')
      await expect(verdict.locator('.right')).toBeHidden()
      await expect(verdict.locator('.review')).toBeVisible()
      await article.getByRole('button', { name: 'Clear choice' }).press('Enter')
      await expect(article.getByRole('radio', { checked: true })).toHaveCount(0)
      await expect(verdict.locator('b:visible')).toHaveCount(0)
      await expect(verdict).toBeVisible()
      await answer.check()
      await expect(page.getByRole('radio', { checked: true })).toHaveCount(index + 1)
    }
    await page.emulateMedia({ media: 'print' })
    await expect(page.locator('.prediction:visible, .verdict b:visible')).toHaveCount(0)
    await expect(page.locator('ol:visible')).toHaveCount(4)
    expect(requests).toEqual(initial)
    expect(page.url()).toBe(target)
  })
})

function evidence(table: Locator) {
  return table.locator('tr').evaluateAll(rows => rows.map(row =>
    [...row.querySelectorAll('th,td')].map(cell =>
      ((cell.querySelector('bdi') ?? cell) as HTMLElement).innerText.replace(/\s+/g, ' ').trim())))
}

test('Worksheet progress follows current grades and keeps the download explicit', async ({ page: parent }) => {
  await withTemporaryLab(parent, { worksheet: true }, async (page, origin) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const incident = page.getByRole('combobox', { name: 'Incident', exact: true })
    const progress = page.getByRole('status').filter({ hasText: /of 4 incidents passed/ })
    const reports = page.getByRole('link', { name: 'Go to demo reports' })
    const downloads: string[] = []
    page.on('download', file => downloads.push(file.suggestedFilename()))
    await page.goto(origin)
    await expect(incident).toHaveValue('s3-003')
    await expect(progress).toHaveCount(0)
    // Starting out of order must skip the case we already finished.
    const tasks = ['iam-001', 's3-003', 'trail-001', 'kms-001']
    await incident.selectOption(tasks[0])
    for (const [index, id] of tasks.entries()) {
      await expect(incident).toHaveValue(id)
      await expect(page.getByRole('region', { name: 'Comparison results' })).toHaveCount(0)
      await button('Compare grades').click()
      await page.getByRole('link', { name: 'Open current ' + id.toUpperCase() + ' attempt' }).click()
      await page.setViewportSize({ width: 1280, height: 720 })
      await repairB(page, id)
      await expect(page.getByRole('main')).toHaveAccessibleDescription('Local score 100 out of 100. Passed.')
      let earlyLink: boolean | undefined
      if (index === tasks.length - 1) {
        await page.route('**/api/history', async route => {
          earlyLink = await reports.isVisible()
          await route.continue()
        }, { times: 1 })
      }
      await page.getByRole('link', { name: 'All incidents' }).click()
      await expect(incident).toHaveValue(id)
      await expect(progress).toHaveText((index + 1) + ' of 4 incidents passed')
      if (index === tasks.length - 1) expect(earlyLink).toBe(false)
      await page.setViewportSize({ width: 320, height: 568 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
      if (index < tasks.length - 1) {
        await expect(reports).toHaveCount(0)
        const next = button('Next · ' + tasks[index + 1].toUpperCase())
        // Move focus while the replay is in flight. Its arrival must leave the keyboard alone.
        await page.route('**/api/history', async route => {
          await next.focus()
          await route.continue()
        }, { times: 1 })
        if (index === 0) {
          await button('Compare grades').click()
          await expect(page.getByRole('region', { name: 'Comparison results' })).toBeVisible()
        } else {
          await page.getByRole('button', { name: /Explain grade · Later check/ }).click()
          await expect(page.getByRole('region', { name: 'Report review' })).toBeVisible()
        }
        await expect(next).toBeFocused()
        await next.press('Enter')
        await expect(incident).toBeFocused()
      }
    }
    await reports.press('Enter')
    await expect(button('Download demo reports')).toBeFocused()
    await expect(button('Download demo reports')).toBeInViewport({ ratio: 1 })
    expect(downloads).toEqual([])
    await page.setViewportSize({ width: 1280, height: 720 })
    await page.goto(origin + '/s3-003')
    await button('Restart lab').click()
    await expect(page.getByText(/Save the ZIP from All incidents first/)).toBeVisible()
    await button('Start new attempt').click()
    await expect(button('Start new attempt')).toHaveCount(0)
    await page.getByRole('link', { name: 'All incidents' }).click()
    await expect(incident).toHaveValue('kms-001')
    await expect(progress).toHaveCount(0)
    await expect(reports).toHaveCount(0)
    expect(downloads).toEqual([])
  })
})

test('Every printed worksheet pair replays in the browser and accepts an independent third repair', { tag: '@guide' }, async ({ page: guide }) => {
  await guide.goto(pathToFileURL(resolve('../docs/demo-comparisons.html')).href)
  await withTemporaryLab(guide, { worksheet: true }, async (page, origin, pathname) => {
    expect(pathname).toBe('/')
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const incident = page.getByRole('combobox', { name: 'Incident', exact: true })
    const comparison = page.getByRole('region', { name: 'Comparison results' })
    const sheet = page.locator('.worksheet-question')
    const pairs: Record<string, unknown>[] = []
    page.on('request', request => {
      if (request.url() === origin + '/api/history' && request.method() === 'POST') {
        const payload = request.postDataJSON()
        if ('current' in payload) pairs.push(payload)
      }
    })
    await page.goto(origin)
    await expect(page.getByRole('heading', { name: 'Same score, different repairs' })).toBeVisible()
    const tasks = [
      { id: 's3-003', score: 60, prediction: 'Seal', message: 'Correct prediction' },
      { id: 'iam-001', score: 80, prediction: 'shift-handover', message: 'Check the evidence' },
      { id: 'trail-001', score: 50, prediction: '', message: 'What to notice' },
      { id: 'kms-001', score: 85, prediction: 'Incremental restore', message: 'Correct prediction' },
    ]
    for (const [index, task] of tasks.entries()) {
      const { id, score, prediction, message } = task
      await incident.selectOption(id)
      await expect(sheet).toContainText('Both scored ' + score + '/100')
      await expect(comparison).toHaveCount(0)
      await page.setViewportSize({ width: 1170, height: 680 })
      await page.evaluate(async () => { await document.fonts.ready })
      await expect(button('Compare grades')).toBeInViewport({ ratio: 1 })
      await expect(button('Check details and downloads')).toBeInViewport({ ratio: 1 })
      await page.setViewportSize({ width: 1280, height: 720 })
      const offline = guide.getByRole('article').nth(index)
      await expect(offline.locator('legend')).toHaveText(await sheet.locator('legend').innerText())
      await expect(offline.locator('.choices label')).toHaveText(await sheet.locator('.choices label').allInnerTexts())
      const printed = await evidence(offline.getByRole('table'))
      expect(await evidence(sheet.getByRole('table'))).toEqual(printed)
      await expect(button('Compare grades')).toBeInViewport({ ratio: 1 })
      if (index === 0) await guideImage(page, 'worksheet', { height: 740, width: 1280, include: button('Compare grades') })
      if (process.env.CDL_SCREENSHOTS) await page.screenshot({ path: '../dist/worksheet-live-' + id + '.png' })
      await page.setViewportSize({ width: 320, height: 650 })
      await expect(sheet.getByRole('radio')).toHaveCount(3)
      expect(await evidence(sheet.getByRole('table'))).toEqual(printed)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
      await button('Check details and downloads').press('Enter')
      await expect(page.getByRole('combobox', { name: 'Earlier check · A' })).toBeVisible()
      await expect(page.getByRole('combobox', { name: 'Later check · B' })).toBeVisible()
      await button('Hide check details').press('Enter')
      if (prediction) await sheet.getByRole('radio', { name: prediction, exact: true }).check()
      await button('Compare grades').press('Enter')
      await expect(comparison).toBeFocused()
      await expect(comparison).toContainText(message)
      await offline.locator('summary').press('Enter')
      const explanation = await offline.locator('.verdict').innerText()
      await expect(comparison.locator('.worksheet-answer')).toContainText(explanation)
      await expect(comparison).toContainText('Same total')
      await expect(comparison.locator('.pair-title small')).toHaveText(['Repair A', 'Repair B'])
      const paper = comparison.locator('.worksheet-paper')
      await expect(paper).toBeHidden()
      const question = await sheet.locator('legend').innerText()
      await page.emulateMedia({ media: 'print' })
      await expect(sheet).toBeHidden()
      await expect(paper).toBeVisible()
      await expect(paper.locator('p')).toHaveText(question)
      expect(await evidence(paper.getByRole('table'))).toEqual(printed)
      await expect(comparison.getByText(message, { exact: true })).toBeHidden()
      await expect(comparison.locator('.worksheet-answer')).toBeVisible()
      await page.emulateMedia({ media: 'screen' })
      await expect(paper).toBeHidden()
      expect(pairs.at(-1)).toEqual({
        scenario: id, attempt: 1, baseline: index === 0 ? 4 : 1, current: index === 0 ? 6 : 2,
        listed: [
          { revision: index === 0 ? 4 : 1, checked: expect.any(String), score },
          { revision: index === 0 ? 6 : 2, checked: expect.any(String), score },
        ],
      })
      await page.getByRole('link', { name: 'Open current ' + id.toUpperCase() + ' attempt' }).click()
      await expect(page.locator('.reopened-report')).toContainText('Repair B scored ' + score + '/100')
      const changes = page.getByText('Compare with previous check', { exact: true })
      await expect(changes).toHaveCount(0)
      await page.setViewportSize({ width: 1280, height: 720 })
      await repairB(page, id)
      await expect(page.getByRole('main')).toHaveAccessibleDescription('Local score 100 out of 100. Passed.')
      await expect(page.locator('.reopened-report')).toHaveCount(0)
      await changes.press('Enter')
      await expect(comparison).toContainText('+' + (100 - score) + ' points')
      await expect(comparison).toContainText('Later repair · Passed')
      await expect(comparison.getByRole('link')).toHaveCount(0)
      await expect(changes).toBeFocused()
      await changes.press('Enter')
      await expect(comparison).toHaveCount(0)
      await page.getByRole('link', { name: 'All incidents' }).click()
      await expect(incident).toHaveValue(id)
      await button('Compare grades').click()
      await expect(comparison).toContainText('+' + (100 - score) + ' points')
      await expect(comparison).toContainText('Later repair · Passed')
      await expect(sheet).toHaveCount(0)
      await expect(comparison.locator('.worksheet-answer')).toHaveCount(0)
      await button('Original A and B').click()
      await expect(sheet).toContainText('Both scored ' + score + '/100')
      await expect(comparison).toHaveCount(0)
      await button('Compare grades').click()
      await expect(comparison).toContainText('Same total')
      await button('Latest two checks').click()
      await expect(sheet).toHaveCount(0)
      await expect(comparison).toHaveCount(0)
      await button('Compare grades').click()
      await expect(comparison).toContainText('Later repair · Passed')
    }
  })
})

test('The handout prints four original questions or explanations without changing practice', { tag: '@guide' }, async ({ page: parent }) => {
  for (const path of ['/handout', '/api/handout']) expect((await parent.request.get(path)).status()).toBe(404)
  await withTemporaryLab(parent, { worksheet: true }, async (page, origin) => {
    await page.goto(origin)
    await expect(page.getByRole('button', { name: 'Download progress' })).toHaveCount(0)
    expect((await page.request.get(origin + '/api/progress')).status()).toBe(404)
    const link = page.getByRole('link', { name: /Print handout/ })
    await expect(link).toHaveAttribute('href', '/handout')
    await expect(link).toHaveAttribute('target', '_blank')
    await page.getByRole('radio', { name: 'Seal' }).check()
    const initial = await (await page.request.get(origin + '/api/dashboard')).json()
    const requests: string[] = []
    page.on('request', request => {
      if (request.method() !== 'GET' || !request.url().startsWith(origin + '/')) requests.push(request.url())
    })
    await page.goto(origin + '/handout')
    const articles = page.getByRole('article')
    const explanations = page.getByRole('checkbox', { name: 'Include explanations' })
    await expect(articles).toHaveCount(4)
    await expect(explanations).not.toBeChecked()
    await page.evaluate(() => document.fonts.ready)
    const original = []
    for (const article of await articles.all()) {
      await expect(article.getByRole('listitem')).toHaveCount(3)
      original.push(await evidence(article.getByRole('table')))
    }
    await expect(page.locator('.worksheet-answer')).toHaveCount(0)
    for (const mode of ['questions', 'answers']) {
      if (mode === 'answers') {
        await explanations.press('Space')
        await expect(page.locator('.worksheet-answer')).toHaveCount(4)
        await expect(page.locator('.pair-edits')).toHaveCount(4)
      }
      for (const width of [320, 760, 1280]) {
        await page.setViewportSize({ width, height: 740 })
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
      }
      await page.emulateMedia({ media: 'print' })
      await expect(page.getByRole('button', { name: 'Print all four' })).toBeHidden()
      await expect(page.locator('.handout-lines:visible')).toHaveCount(mode === 'questions' ? 8 : 0)
      for (const [i, article] of (await articles.all()).entries()) {
        expect(await evidence(article.getByRole('table').first())).toEqual(original[i])
        await expect(article).toContainText('python lab.py demo --worksheet')
        if (i > 0) await expect(article).toHaveCSS('break-before', 'page')
      }
      for (const width of [793, 816]) {
        await page.setViewportSize({ width, height: width === 793 ? 1122 : 1056 })
        expect(await articles.evaluateAll(items => items.every(el => el.clientHeight < innerHeight))).toBe(true)
      }
      await expect(page).toHaveTitle('BlueDamLab worksheet - ' + (mode === 'answers' ? 'Answers' : 'Questions'))
      await guideHandout(page, mode)
      if (process.env.CDL_SCREENSHOTS) {
        await page.pdf({ path: '../dist/handout-' + mode + '.pdf', format: 'A4', tagged: true })
      }
      await page.emulateMedia({ media: 'screen' })
    }
    expect(requests).toEqual([])
    expect(await (await page.request.get(origin + '/api/dashboard')).json()).toEqual(initial)
  })
})

test('A demo ZIP contains verified checks after the cards refresh, without editing practice', { tag: '@guide' }, async ({ page: parent }, testInfo) => {
  await withTemporaryLab(parent, { worksheet: true }, async (page, origin) => {
    const dashboard = async () => (await page.request.get(origin + '/api/dashboard')).json()
    const before = await dashboard()
    const downloads: string[] = []
    page.on('download', file => downloads.push(file.suggestedFilename()))
    await page.setViewportSize({ width: 320, height: 640 })
    await page.goto(origin)
    const save = page.getByRole('button', { name: 'Download demo reports' })
    await save.scrollIntoViewIfNeeded()
    await expect(save).toBeInViewport({ ratio: 1 })
    await expect(save).toHaveAccessibleDescription(/excludes drafts, notes and earlier attempts/)
    await page.route('**/api/demo-reports', async route => {
      const positions = route.request().postDataJSON()
      positions['iam-001'][1]++
      const response = await route.fetch({ postData: positions })
      expect(response.status()).toBe(409)
      await route.fulfill({ response })
    }, { times: 1 })
    await save.click()
    await expect(page.getByRole('alert')).toContainText('Saved progress changed')
    expect(downloads).toHaveLength(0)
    const [file] = await Promise.all([page.waitForEvent('download'), save.click()])
    expect(downloads).toEqual([expect.stringMatching(/^BlueDamLab-demo-reports-\d{8}T\d{6}Z\.zip$/)])
    const help = page.getByRole('status').filter({ hasText: 'Check your download' })
    await expect(help).toContainText('choose Review ZIP')
    await help.getByText('Check from a terminal').click()
    await expect(help.locator('code').first()).toHaveText('python lab.py review "' + downloads[0] + '" --compare')
    await help.getByText('Continue this demo later').click()
    await expect(help.locator('code').last()).toHaveText('python lab.py demo --from-report "' + downloads[0] + '"')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
    const path = testInfo.outputPath(downloads[0])
    await file.saveAs(path)
    const replay = spawnSync('python', ['-E', '-S', '-B', '../lab.py', 'review', path, '--compare', '--json'],
      { encoding: 'utf8' })
    expect(replay.status, replay.stderr || replay.stdout).toBe(1)
    const summary = JSON.parse(replay.stdout)
    expect(summary).toMatchObject({ total: 8, status: 'verified', passed: false })
    expect(summary.incidents.map((group: { checks: { score: number }[] }) => group.checks.map(c => c.score)))
      .toEqual([[60, 60], [80, 80], [50, 50], [85, 85]])
    expect(await dashboard()).toEqual(before)
    await expect(page.getByText('Saved progress changed')).toHaveCount(0)
    await guideReports(path)
  })
})

async function saveWorksheet(page: Page, path: string) {
  await withTemporaryLab(page, { worksheet: true }, async (source, origin) => {
    await source.goto(origin)
    const [report] = await Promise.all([
      source.waitForEvent('download'),
      source.getByRole('button', { name: 'Download demo reports' }).click(),
    ])
    await report.saveAs(path)
  })
}

test('A single graded check in a ZIP explains the result without a comparison', async ({ page: parent }, testInfo) => {
  const path = testInfo.outputPath('one check.zip')
  await withTemporaryLab(parent, { demo: true }, async (page, origin) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    await page.goto(origin + '/s3-003')
    await button('Review evidence').click()
    await button('Open recovery').click()
    await button('Check recovery').click()
    await expect(page.locator('.rr-result')).toContainText('/ 100')
    await page.getByRole('link', { name: 'All incidents' }).click()
    const [file] = await Promise.all([page.waitForEvent('download'), button('Download demo reports').click()])
    await file.saveAs(path)
    await button('Compare saved reports').click()
    await button('Downloaded files').click()
    await page.getByLabel('Baseline report').setInputFiles(path)
    await page.route('**/api/review', async route => {
      await button('Clear files').focus()
      await route.continue()
    }, { times: 1 })
    await button('Review ZIP').click()
    const review = page.getByRole('region', { name: 'Demo ZIP review' })
    await expect(review).toContainText('One saved grade matches local replay')
    await expect(button('Clear files')).toBeFocused()
    await expect(review.getByText(/Compare first and latest/)).toHaveCount(0)
    await review.getByText('Explain S3-003 revision 1').click()
    await expect(review.getByText(/Dispatch reads/)).toBeVisible()
    await expect(review.getByText('Approved contents', { exact: true })).toBeVisible()
    await expect(review.getByText(/Review first/)).toBeVisible()
  })
  await withTemporaryLab(parent, { report: path }, async (page, origin) => {
    await page.goto(origin)
    await expect(page.getByText(/Reopened from ZIP/)).toContainText('S3-003.')
    await expect(page.getByRole('link', { name: /IAM-001/ })).toContainText('Not started')
    await expect(page.getByRole('link', { name: /TRAIL-001/ })).toContainText('Not started')
    await page.getByRole('link', { name: /S3-003/ }).click()
    await expect(page.locator('.reopened-report')).toContainText('Latest check from your ZIP')
  })
})

test('Resume all latest graded repairs from a demo ZIP and retry to full marks', async ({ page: parent }, testInfo) => {
  const path = testInfo.outputPath('start again.ZIP')
  await saveWorksheet(parent, path)
  const original = await readFile(path)
  await withTemporaryLab(parent, { report: path }, async (page, origin, pathname) => {
    expect(pathname).toBe('/')
    await page.setViewportSize({ width: 320, height: 640 })
    await page.goto(origin)
    await expect(page.getByRole('heading', { name: 'Continue your demo' })).toBeVisible()
    await expect(page.getByText(/Reopened from ZIP/)).toContainText('S3-003, IAM-001, TRAIL-001, KMS-001')
    await expect(page.getByText('Print handout')).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
    await page.getByRole('button', { name: 'How it works' }).click()
    await expect(page.getByRole('dialog')).toContainText('Keep the original ZIP')
    await page.keyboard.press('Escape')
    for (const [id, score] of Object.entries({ 's3-003': 60, 'iam-001': 80, 'trail-001': 50, 'kms-001': 85 })) {
      const card = page.getByRole('link', { name: new RegExp(id.toUpperCase()) })
      await expect(card).toContainText('Last grade ' + score + '/100')
      await card.click()
      await expect(page.locator('.reopened-report')).toContainText('Latest check from your ZIP')
      await expect(page.locator('.reopened-report')).toContainText(score + '/100')
      await expect(page.getByText('Compare with previous check', { exact: true })).toHaveCount(0)
      await page.setViewportSize({ width: 1200, height: 800 })
      await repairB(page, id)
      await expect(page.getByRole('main')).toHaveAccessibleDescription('Local score 100 out of 100. Passed.')
      await expect(page.locator('.reopened-report')).toHaveCount(0)
      await page.getByText('Compare with previous check', { exact: true }).click()
      await expect(page.locator('.pair-result')).toContainText('+' + (100 - score) + ' points')
      await page.getByRole('link', { name: 'All incidents' }).click()
      await expect(card).toContainText('Last grade 100/100')
    }
    const [next] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button', { name: 'Download demo reports' }).click(),
    ])
    const revised = testInfo.outputPath('checked again.zip')
    await next.saveAs(revised)
    const replay = spawnSync('python', ['-E', '-S', '-B', '../lab.py', 'review', revised, '--compare', '--json'],
      { encoding: 'utf8' })
    expect(replay.status, replay.stderr || replay.stdout).toBe(0)
    expect(JSON.parse(replay.stdout)).toMatchObject({ total: 8, status: 'verified', passed: true })
  })
  expect(await readFile(path)).toEqual(original)
})

test('A ZIP distinguishes the last lost original from the overall recovery', async ({ page: parent }, testInfo) => {
  const path = testInfo.outputPath('evidence loss.zip')
  await withTemporaryLab(parent, { worksheet: true }, async (page, origin) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    await page.goto(origin + '/s3-003')
    await repairB(page, 's3-003')
    await expect(page.locator('.rr-result')).toContainText('100 / 100')
    await button('Review recovery').click()
    await button('Remove local-r03').click()
    await button('Remove version').click()
    await button('Check recovery').click()
    await expect(page.locator('.rr-result')).toContainText('80 / 100')
    await page.getByRole('link', { name: 'All incidents' }).click()
    await expect(page.getByRole('status').filter({ hasText: /incidents passed/ })).toHaveCount(0)
    const [file] = await Promise.all([page.waitForEvent('download'), button('Download demo reports').click()])
    await file.saveAs(path)
  })
  await parent.setViewportSize({ width: 320, height: 640 })
  await parent.goto('/')
  const button = (name: string) => parent.getByRole('button', { name, exact: true })
  await button('Compare saved reports').click()
  await parent.getByLabel('Baseline report').setInputFiles(path)
  await button('Review ZIP').click()
  const result = parent.getByRole('region', { name: 'Demo ZIP review' })
  await expect(result.locator('.zip-delta')).toContainText('Revisions 8 → 10 · -20 points')
  await expect(result.locator('.zip-delta')).toContainText('The previous repair passed')
  await result.getByText('Compare last two S3-003 repairs').press('Enter')
  const recent = result.locator('details').filter({ hasText: 'Compare last two S3-003 repairs' })
  await expect(recent).toContainText('Evidence intact · 20 → 0 points')
  await expect(recent).toContainText('Dispatch reader · approved → approved')
  await expect(recent).toContainText('local-r03')
  await result.getByText('Compare first and latest S3-003 repairs').press('Enter')
  await expect(result.getByText('+20 points', { exact: true })).toBeVisible()
  expect(await parent.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await parent.emulateMedia({ media: 'print' })
  await expect(result.locator('.zip-delta')).toBeVisible()
  await expect(recent).toBeHidden()
  await expect(result.getByText('+20 points', { exact: true })).toBeHidden()
})

test('Reopen a completed ZIP in a different session and inspect the equal-score repairs', async ({ page }, testInfo) => {
  const path = testInfo.outputPath('review copy.zip')
  await saveWorksheet(page, path)
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.setViewportSize({ width: 320, height: 568 })
  await page.goto('/')
  await button('Compare saved reports').click()
  const baseline = page.getByLabel('Baseline report')
  const current = page.getByLabel('Current report')
  const review = page.getByRole('region', { name: 'Demo ZIP review' })
  await current.setInputFiles(path)
  await baseline.setInputFiles({ name: 'baseline.json', mimeType: 'application/json', buffer: Buffer.from('{}') })
  await button('Review ZIP').click()
  await expect(page.getByRole('alert')).toContainText('one demo ZIP')
  await baseline.setInputFiles([])
  await button('Review ZIP').click()
  await expect(review).toBeFocused()
  await expect(review).toContainText('8 saved grades match local replay')
  for (const [scenario, score] of [['S3-003', 60], ['IAM-001', 80], ['TRAIL-001', 50], ['KMS-001', 85]] as const) {
    const scores = review.getByRole('list', { name: scenario + ' scores' })
    await expect(scores.getByRole('listitem')).toHaveCount(2)
    await expect(scores).toContainText(score + '/100')
    const show = review.getByText('Explain ' + scenario + ' revision ' + (scenario === 'S3-003' ? 6 : 2))
    await show.press('Enter')
    const breakdown = review.locator('details').filter({ hasText: 'Explain ' + scenario + ' revision' })
    await expect(breakdown.getByText(/Review first/)).toBeVisible()
    await expect(breakdown.locator('dt').first()).toBeVisible()
    expect(await breakdown.getByRole('listitem').count()).toBeGreaterThan(0)
    await review.getByText('Compare first and latest ' + scenario + ' repairs').click()
    await expect(review.getByRole('region', { name: 'Comparison results' }).last()).toContainText('Same total')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  }
  await review.getByText('Try another repair from this ZIP').click()
  await expect(review.getByText(/demo --from-report/)).toBeVisible()
  await page.emulateMedia({ media: 'print' })
  await expect(review.getByText(/demo --from-report/)).toBeHidden()
  await expect(review.getByText(/Review first/).first()).toBeHidden()
  await expect(review.getByText('BlueDamLab · Demo ZIP review')).toBeVisible()
  await expect(page.locator('html')).toHaveCSS('background-color', 'rgb(255, 255, 255)')
  await expect(review.locator('details').first()).toBeHidden()
  await page.emulateMedia({ media: 'screen' })
  await button('Clear files').click()
  await expect(review).toHaveCount(0)
  await expect(baseline).toBeFocused()
  await baseline.setInputFiles({ name: 'incomplete.zip', mimeType: 'application/zip', buffer: Buffer.from('PK') })
  await button('Review ZIP').click()
  await expect(page.getByRole('alert')).toContainText('original ZIP')
  await expect(review).toHaveCount(0)
})

test('Later worksheet repairs can return to B even with a partial score history', async ({ page: parent }) => {
  await withTemporaryLab(parent, { worksheet: true }, async (page, origin) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const compare = button('Compare grades')
    const shortcut = button('Repair B to latest')
    const results = page.getByRole('region', { name: 'Comparison results' })
    await page.goto(origin + '/s3-003')
    await button('Review recovery').click()
    await button('Check recovery').click()
    await expect(page.locator('.rr-result')).toContainText('60 / 100')
    await page.route('**/api/recovery', async route => {
      const response = await route.fetch()
      const state = await response.json()
      await route.fulfill({ response, json: { ...state, history: state.history.slice(-2), partialHistory: true } })
    })
    await page.reload()
    await expect(page.locator('.rr-result')).toContainText('60 / 100')
    await expect(page.locator('.reopened-report')).toHaveCount(0)
    await page.unroute('**/api/recovery')
    await button('Review recovery').click()
    await button('Copy local-r01 as current').click()
    await button('Check recovery').click()
    await expect(page.locator('.rr-result')).toContainText('100 / 100')
    await page.getByRole('link', { name: 'All incidents' }).click()
    await page.setViewportSize({ width: 320, height: 640 })
    await compare.click()
    await expect(results).toContainText('Revisions 7 → 9')
    await shortcut.press('Enter')
    await expect(shortcut).toHaveAttribute('aria-pressed', 'true')
    await expect(results).toHaveCount(0)
    await compare.click()
    await expect(results).toContainText('Revisions 6 → 9')
    await expect(results).toContainText('+40 points')
    await expect(results.locator('.worksheet-answer')).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
    await button('Original A and B').click()
    await expect(shortcut).toHaveAttribute('aria-pressed', 'false')
    await compare.click()
    await expect(results).toContainText('Revisions 4 → 6')
  })
})

test('Another tab can add an equal grade without replacing the comparison on screen', async ({ page: parent }) => {
  await withTemporaryLab(parent, { worksheet: true }, async (page, origin) => {
    await page.goto(origin)
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const comparison = page.getByRole('region', { name: 'Comparison results' })
    await button('Compare grades').click()
    await expect(comparison).toContainText('Revisions 4 → 6')
    const other = await page.context().newPage()
    try {
      await other.goto(origin + '/s3-003')
      await other.getByRole('button', { name: 'Review recovery', exact: true }).click()
      await other.getByRole('button', { name: 'Check recovery', exact: true }).click()
      await expect(other.getByRole('main')).toHaveAccessibleName(/Debrief/)
      await page.bringToFront()
      await expect(page.getByText(/A newer check scored 60/)).toBeVisible()
      await expect(comparison).toContainText('Revisions 4 → 6')
      await page.setViewportSize({ width: 320, height: 720 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
      await button('Load latest checks').click()
      await expect(comparison).toHaveCount(0)
      await button('Compare grades').click()
      await expect(comparison).toContainText('Revisions 6 → 7')
      await expect(comparison).toContainText('The submitted answers are the same.')
      await expect(page.getByText(/A newer check scored/)).toHaveCount(0)
      await button('Original A and B').click()
      await expect(page.getByText('Both scored 60/100')).toBeVisible()
    } finally {
      await other.close()
    }
  })
})
