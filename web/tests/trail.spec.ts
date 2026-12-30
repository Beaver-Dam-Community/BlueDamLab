import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { execFileSync } from 'node:child_process'

test('Audit a gap, test an overbroad repair, export a passing log and resume', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('request', (req) => {
    if (!req.url().startsWith('http://127.0.0.1:18772/')) errors.push(req.url())
  })
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const capture = async (name: string) => {
    if (process.env.CDL_SCREENSHOTS) {
      await page.evaluate(async () => {
        await document.fonts.ready
        window.scrollTo({ top: 0, behavior: 'instant' })
      })
      await page.screenshot({
        path: '../dist/trail-' + name + '.png',
        fullPage: true,
        animations: 'disabled',
      })
    }
  }
  const grade = async (n: number) => {
    await button('Check coverage').click()
    await expect(page.locator('.ta-score')).toContainText(n + ' / 100')
    await expect(page.locator('.ta-check')).toHaveCount(8)
  }
  await page.goto('/')
  const card = page.getByRole('link', { name: /TRAIL-001/ })
  await expect(card).toContainText('Not started')
  await capture('dashboard')
  await card.click()
  await expect(page).toHaveTitle('TRAIL-001 · BlueDamLab')
  await expect(page.getByRole('heading', { name: 'The Missing Audit Trail' })).toBeVisible()
  await capture('brief')
  const target = await page.locator('.ta-scope code').innerText()
  await button('Review evidence').click()
  await expect(page.locator('.ta-receipt')).toHaveCount(6)
  await capture('evidence')
  await button('Skipped').click()
  const missing = page.locator('.ta-receipt').filter({ hasText: target })
  const gap = await missing.first().innerText()
  const cause = gap.includes('PutObject')
    ? /misses object writes/
    : (await missing.count()) === 2
      ? /only one subfolder/
      : /misses object reads/
  await missing.first().click()
  await page.getByRole('radio', { name: cause }).check()
  await expect(page.locator('.saved')).toContainText('Saved locally')
  await page.reload()
  await expect(page.getByRole('radio', { name: cause })).toBeChecked()
  await button('Edit selectors').click()
  await page.getByRole('checkbox', { name: /Object reads/ }).check()
  await page.getByRole('checkbox', { name: /Object writes/ }).check()
  const prefix = page.getByRole('textbox', { name: 'Object ARN starts with' })
  await prefix.fill(target.slice(0, -1))
  await expect(page.getByText('5 of 6 recorded')).toBeVisible()
  await capture('draft')
  await grade(70)
  const main = page.getByRole('main', { name: 'TRAIL-001 · Debrief' })
  await expect(main).toBeFocused()
  await expect(main).toHaveAccessibleDescription('Local score 70 out of 100. 2 checks need review.')
  await page.setViewportSize({ width: 320, height: 720 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await button('Review 2 checks').press('Enter')
  const archive = page.getByRole('group', { name: 'Archive boundary, 0 of 10 points' })
  await expect(archive).toBeFocused()
  await expect(archive).toBeInViewport({ ratio: 1 })
  await expect(archive).toHaveAccessibleDescription(/trailing slash/)
  await page.keyboard.press('Tab')
  await expect(page.getByRole('group', { name: 'Future keys, 0 of 20 points' })).toBeFocused()
  await page.setViewportSize({ width: 1440, height: 900 })
  await expect(page.locator('.ta-check').filter({ hasText: 'Archive boundary' })).toContainText('0/10')
  await button('Review selectors').click()
  await prefix.fill(target)
  await expect(page.getByText('4 of 6 recorded')).toBeVisible()
  await grade(100)
  await expect(main).toHaveAccessibleDescription('Local score 100 out of 100. Passed.')
  await expect(button('Review 2 checks')).toHaveCount(0)
  await expect(page.locator('.ta-score')).toContainText('+30 since last check')
  await expect(page.locator('.ta-record')).toHaveCount(6)
  await capture('grade')
  const fetchFile = async (label: string) => {
    const download = page.waitForEvent('download')
    await button(label).click()
    return readFile(await (await download).path(), 'utf8')
  }
  const savedFile = page.waitForEvent('download')
  await button('Download report').click()
  const path = await (await savedFile).path()
  const report = JSON.parse(await readFile(path, 'utf8'))
  const recalculated = JSON.parse(
    execFileSync('python', ['-E', '-S', '../lab.py', 'review', path, '--compare', '--json'], { encoding: 'utf8' }),
  )
  expect(recalculated.comparison).toEqual({ matches: true, differences: [] })
  expect(recalculated.checks).toEqual(report.report.checks)
  await page.getByText('Verify a downloaded report').click()
  const verify = page.getByLabel('Verify saved report')
  await verify.setInputFiles({
    name: 'report.json.crdownload', mimeType: 'application/json', buffer: await readFile(path),
  })
  await expect(page.locator('.verify-report')).toContainText('Wait for the download')
  await verify.setInputFiles({ name: 'old.json', mimeType: 'application/json', buffer: Buffer.from('{}') })
  await expect(page.locator('.verify-report')).toContainText('does not match')
  await verify.setInputFiles(path)
  await expect(page.locator('.verify-report')).toContainText('Saved report verified')
  await verify.setInputFiles([])
  await expect(page.locator('.verify-report')).not.toContainText('Saved report verified')
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('nav')).toBeHidden()
  await expect(page.locator('.ta-score')).toBeVisible()
  await page.emulateMedia({ media: 'screen' })
  expect(report.report.score).toBe(100)
  expect(report.history.map((r: { score: number }) => r.score)).toEqual([70, 100])
  const log = (await fetchFile('Export log (.jsonl)'))
    .trim()
    .split('\n')
    .map((line) => JSON.parse(line))
  expect(log).toEqual(
    report.report.results
      .filter((r: { recorded: boolean }) => r.recorded)
      .map((r: { event: object }) => r.event),
  )
  expect(log).toHaveLength(4)
  await page.getByRole('link', { name: 'All incidents' }).click()
  await expect(card).toContainText('Passed')
  await card.click()
  await expect(page.locator('.ta-score')).toContainText('100 / 100')
  await button('Review selectors').click()
  await page.getByRole('checkbox', { name: /Management writes/ }).uncheck()
  await page.getByRole('link', { name: 'All incidents' }).click()
  await expect(card).toContainText('Recheck needed')
  await card.click()
  await grade(90)
  await expect(main).toHaveAccessibleDescription('Local score 90 out of 100. 1 check needs review.')
  await expect(page.getByText('Lost 10')).toBeVisible()
  await button('Restart lab').click()
  await button('Cancel').click()
  await expect(page.locator('.ta-score')).toContainText('90 / 100')
  await button('Restart lab').click()
  await button('Start new attempt').click()
  await expect(page.getByText('Attempt 2 · Fictional records')).toBeVisible()
  await button('Review evidence').click()
  await expect(page.locator('input:checked')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('Audit workspace fits narrow screens and keeps keyboard navigation usable', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await page.goto('/trail-001')
  const open = page.getByRole('button', { name: 'Open menu' })
  await open.click()
  await page.keyboard.press('Escape')
  await expect(open).toBeFocused()
  for (const name of ['Briefing', 'Evidence', 'Selectors', 'Debrief']) {
    await open.click()
    await page
      .locator('nav')
      .getByRole('button', { name: new RegExp(name) })
      .click()
    await expect(page.locator('.crumb strong')).toHaveText(name)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
    if (process.env.CDL_SCREENSHOTS)
      await page.screenshot({ path: '../dist/mobile-trail-' + name + '.png', animations: 'disabled' })
  }
})

test('Two tabs cannot silently overwrite a newer audit draft', async ({ context, page }) => {
  const later = await context.newPage()
  for (const tab of [page, later]) {
    await tab.goto('/trail-001')
    await tab.getByRole('button', { name: 'Selectors', exact: true }).click()
  }
  await page.getByRole('textbox').fill('arn:aws:s3:::desk-a/')
  await expect(page.locator('.saved')).toHaveText('Saved locally')
  await later.getByRole('textbox').fill('arn:aws:s3:::desk-b/')
  await expect(later.getByRole('alert')).toContainText('Another tab')
  const downloaded = later.waitForEvent('download')
  await later.getByRole('button', { name: 'Download draft' }).click()
  const backup = JSON.parse(await readFile(await (await downloaded).path(), 'utf8'))
  expect(backup.draft.prefix).toBe('arn:aws:s3:::desk-b/')
  await later.getByRole('button', { name: 'Reload' }).click()
  await expect(later.getByRole('textbox')).toHaveValue('arn:aws:s3:::desk-a/')
})
