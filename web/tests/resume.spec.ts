import { expect, test } from '@playwright/test'
import { spawnSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'

test.use({ baseURL: 'http://127.0.0.1:18776' })

test('IAM can restore an interrupted edit after the original tab closes', async ({ page, context }) => {
  await page.goto('/iam-001')
  await page.getByRole('button', { name: 'Findings' }).click()
  await page.route('**/api/save', route => route.abort())
  await page.getByRole('combobox').selectOption('EV-003')
  await expect(page.getByRole('alert')).toBeVisible()
  await page.close()
  const next = await context.newPage()
  await next.goto('/iam-001')
  await next.getByRole('button', { name: 'Restore draft' }).click({ timeout: 4000 })
  await expect(next.getByRole('combobox')).toHaveValue('EV-003')
  await next.reload()
  await expect(next.getByRole('combobox')).toHaveValue('EV-003')
  await expect(next.getByRole('dialog')).toHaveCount(0)
})

test('TRAIL never restores over a newer revision and keeps the unsent draft available', async ({ page }) => {
  await page.goto('/trail-001')
  await page.getByRole('button', { name: 'Selectors', exact: true }).click()
  await page.route('**/api/trail', route =>
    route.request().method() === 'POST' ? route.abort() : route.continue())
  await page.getByRole('textbox').fill('interrupted/')
  await page.getByRole('button', { name: 'Reload' }).click()
  await expect(page.getByRole('button', { name: 'Restore draft' })).toBeVisible()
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
  await button('Retry copy').click({ timeout: 4000 })
  await expect(button('Remove local-copy-1')).toBeVisible()
  await page.route('**/api/recovery', async route => {
    await route.fetch()
    await route.abort()
  }, { times: 1 })
  await button('Check recovery').click()
  await button('Reload').click()
  await button('View saved grade').click({ timeout: 4000 })
  const download = page.waitForEvent('download')
  await button('Download report').click()
  const file = await (await download).path()
  const report = JSON.parse(await readFile(file, 'utf8'))
  expect(report.history).toHaveLength(1)
  expect(report.report.versions).toBe(4)
  const replay = spawnSync('python', ['../lab.py', 'review', file, '--json'], { encoding: 'utf8' })
  expect(replay.status, replay.stderr).toBe(1)
  expect(JSON.parse(replay.stdout).checks).toEqual(report.report.checks)

  await button('Review recovery').click()
  await page.route('**/api/recovery', async route => {
    await route.fetch()
    await route.abort()
  }, { times: 1 })
  await button('Copy local-r01 as current').click()
  await button('Reload').click()
  await expect(page.getByRole('dialog')).toContainText('New version found')
  await expect(button('Retry copy')).toHaveCount(0)
  await button('Keep saved version').click()
  await expect(button('Remove local-copy-2')).toBeVisible()
  await expect(button('Remove local-copy-3')).toHaveCount(0)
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
