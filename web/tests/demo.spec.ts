import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const baseURL = 'http://127.0.0.1:18775'
test.use({ baseURL })

test('Demo runs offline, keeps normal visits separate and grades the full recovery', async ({ page }) => {
  const external: string[] = []
  await page.route('**/*', (route) => {
    if (new URL(route.request().url()).origin === baseURL) return route.continue()
    external.push(route.request().url())
    return route.abort()
  })
  await page.addInitScript(() => localStorage.setItem('s3-003/local/1', '3'))
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const grade = async (score: number) => {
    await button('Check recovery').click()
    await expect(page.locator('.rr-result')).toContainText(score + ' / 100')
  }
  await page.goto('/')
  await expect(page.getByText(/Offline demo · Temporary workspace/)).toBeVisible()
  await expect(page.getByText('Not started')).toHaveCount(2)
  const s3 = page.getByRole('link', { name: /S3-003/ })
  await s3.click()
  await button('Review evidence').click()
  await page.reload()
  await expect(page.getByText('Temporary demo')).toBeVisible()
  await page.getByRole('button', { name: /EV-004/ }).click()
  await page.getByRole('button', { name: /^r01/ }).click()
  await button('Open recovery').click()
  await grade(50)
  await button('Review recovery').click()
  await button('Copy local-r03 as current').click()
  await grade(60)
  await button('Review recovery').click()
  await button('Copy local-r01 as current').click()
  await grade(100)
  const ready = page.waitForEvent('download')
  await button('Download report').click()
  const file = await ready
  const buffer = await readFile(await file.path())
  const { report } = JSON.parse(buffer)
  expect(report.score).toBe(100)
  expect(report.checks).toHaveLength(7)
  await page.getByLabel('Verify saved report').setInputFiles({
    name: file.suggestedFilename(), mimeType: 'application/json', buffer,
  })
  await expect(page.locator('.rr-export-status')).toContainText('Saved report verified')
  await button('Review recovery').click()
  await button('Remove local-r03').click()
  await button('Remove version').click()
  await grade(80)
  await expect(page.locator('.rr-loss')).toContainText('Evidence intact')
  await page.getByRole('link', { name: 'All incidents' }).click()
  await expect(s3).toContainText('80/100')
  await page.getByRole('link', { name: /IAM-001/ }).click()
  await expect(page.getByText('Temporary demo')).toBeVisible()
  expect(await page.evaluate(() => ({ ...localStorage }))).toEqual({ 's3-003/local/1': '3' })
  expect(external).toEqual([])
})
