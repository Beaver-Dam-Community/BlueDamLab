// Check the finished offline kit in a fresh browser without any HTTP access.
import assert from 'node:assert/strict'
import { stat, writeFile } from 'node:fs/promises'
import { dirname, resolve, sep } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { chromium, expect } from '@playwright/test'

const [entry, output] = process.argv.slice(2)
const root = dirname(resolve(entry))
const home = pathToFileURL(entry).href
const browser = await chromium.launch()
try {
  const page = await browser.newPage({ javaScriptEnabled: false })
  const outside = []
  await page.route('**/*', route => {
    const url = route.request().url()
    if (url.startsWith('file:')) return route.continue()
    outside.push(url)
    return route.abort()
  })
  await page.goto(home)
  await expect(page.locator('footer')).not.toContainText('{{build}}')
  const links = await page.locator('a[href], img[src], link[href]').evaluateAll(items =>
    items.map(item => item.href || item.src))
  for (const link of links) {
    const file = fileURLToPath(link)
    assert.ok(file.startsWith(root + sep), 'Expected a file inside the kit')
    assert.ok((await stat(file)).isFile(), 'Missing local file')
  }
  await expect(page.getByText('answer sheets (PDF)')).toBeHidden()
  const cases = ['s3', 'iam', 'trail', 'kms']
  await expect(page.locator('nav .score')).toHaveText(['60 / 100', '80 / 100', '50 / 100', '85 / 100'])
  for (const id of cases) {
    await page.locator('nav a[href$="#' + id + '"]').click()
    const section = page.locator('#' + id)
    await expect(section).toBeInViewport()
    await expect(section.locator('ol')).toBeHidden()
    await page.goto(home)
  }

  const solo = page.locator('.solo')
  await solo.locator('summary').press('Enter')
  await expect(solo.locator('.sheet')).toHaveCount(3)
  for (const desk of ['Dispatch', 'Claims', 'Returns']) {
    const row = solo.locator('.sheet').filter({ hasText: desk })
    const source = 'materials/KMS-001-' + desk
    await expect(row.locator('a').first()).toHaveAttribute('href', source + '.pdf')
    await expect(row.locator('a').last()).toHaveAttribute('href', source + '.json')
    await expect(row.locator('code')).toHaveText('python lab.py demo --from-evidence "../' + source + '.json"')
  }
  await expect(page.locator('.notes')).toBeHidden()

  let card
  for (const open of [false, true]) {
    await page.emulateMedia({ media: 'screen' })
    if (open) {
      await page.locator('.presenter summary').press('Enter')
      await expect(page.locator('.notes dt')).toHaveCount(cases.length)
      await expect(page.locator('.notes dt').last()).toContainText('KMS-001 85 → 100')
      await expect(page.locator('.notes dd').last()).toContainText('Subset')
    }
    await expect(page.locator('.notes')).toBeVisible({ visible: open })
    for (const [width, height] of [[320, 568], [1024, 600], [1280, 720]]) {
      await page.setViewportSize({ width, height })
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        'Presenter page overflows at ' + width)
    }
    await page.emulateMedia({ media: 'print' })
    await expect(solo).toBeHidden()
    await expect(page.locator('.notes')).toBeVisible({ visible: open })
    await expect(page.locator('.intro')).toBeVisible({ visible: !open })
    for (const format of ['A4', 'Letter']) {
      const pdf = await page.pdf({ format, tagged: true, displayHeaderFooter: false })
      const text = pdf.toString('latin1')
      assert.equal(text.match(/\/Type\s*\/Page\b/g)?.length, 1, 'Expected one ' + format + ' page')
      assert.ok(!/\/URI\b|file:\/\//i.test(text), 'Printed page includes a file link')
      if (open && format === 'A4') card = pdf
    }
  }
  assert.equal(outside.length, 0, 'Unexpected external request from presenter kit')
  await writeFile(output, card, { flag: 'wx' })
  console.log('Verified local presenter links, narrow layout and single-page A4 and Letter printing.')
} finally {
  await browser.close()
}
