import { expect, test } from '@playwright/test'

// Keep both attempts independent of parallel tests that grade and restart them.
test.use({ baseURL: 'http://127.0.0.1:18774' })

test('The incident picker explains local practice and resumes the correct step', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveTitle('Incidents · BlueDamLab')
  await expect(page.getByText(/No AWS account required/)).toBeVisible()
  const iam = page.getByRole('link', { name: /IAM-001/ })
  const s3 = page.getByRole('link', { name: /S3-003/ })
  await expect(iam).toHaveAttribute('href', '/iam-001')
  await expect(s3).toHaveAttribute('href', '/s3-003')
  await expect(iam).toContainText('Not started')
  await expect(s3).toContainText('Not started')
  if (process.env.CDL_SCREENSHOTS)
    await page.screenshot({ path: '../dist/dashboard.png', animations: 'disabled' })
  await page.getByRole('button', { name: 'How it works' }).click()
  await expect(page.getByRole('dialog')).toContainText('S3-003')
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
