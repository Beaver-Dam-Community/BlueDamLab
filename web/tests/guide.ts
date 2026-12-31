import type { Locator, Page } from '@playwright/test'
import { copyFile, writeFile } from 'node:fs/promises'
import { constants } from 'node:fs'
import { join } from 'node:path'

const directory = process.env.BDL_GUIDE_DIR

// The guide command supplies a new directory. Avoid overwriting any previous capture.
export async function guideImage(page: Page, name: string, frame: {
  width?: number
  height?: number
  include?: Locator
  crop?: Locator
}) {
  const { height = 900, width = 1440, include, crop } = frame
  if (!directory) return
  const viewport = page.viewportSize()
  const top = await page.evaluate(() => scrollY)
  try {
    await page.setViewportSize({ width, height })
    await page.evaluate(async () => {
      await document.fonts.ready
      window.scrollTo({ top: 0, behavior: 'instant' })
    })
    await page.mouse.move(0, 0)
    // Being in the viewport does not mean a sticky action bar leaves the
    // final line readable. Check both ends of each required row as well.
    if (include) {
      const visible = await include.evaluateAll(rows => rows.length > 0 && rows.every(row => {
        const { left, right, top, bottom } = row.getBoundingClientRect()
        if (left < 0 || right > innerWidth || top < 0 || bottom > innerHeight || bottom <= top) return false
        return [top + 2, bottom - 2].every(y => row.contains(document.elementFromPoint((left + right) / 2, y)))
      }))
      if (!visible) throw new Error('Guide image ' + name + ' would hide part of ' + include.toString())
    }
    const source = crop ?? page
    const image = await source.screenshot({ animations: 'disabled', caret: 'hide' })
    await writeFile(join(directory, name + '.png'), image, { flag: 'wx' })
  } finally {
    if (viewport) await page.setViewportSize(viewport)
    await page.evaluate(y => window.scrollTo({ top: y, behavior: 'instant' }), top)
  }
}

// Give each answer-free sheet a distinct print title so a copied PDF
// cannot silently switch places with a different desk in a presenter kit.
export async function guideCase(page: Page, desk: string, original: string) {
  if (!directory) return
  const name = 'KMS-001-' + desk
  await page.evaluate(label => { document.title = 'BlueDamLab KMS-001 - ' + label }, desk)
  const pdf = await page.pdf({ format: 'A4', tagged: true })
  await writeFile(join(directory, name + '.pdf'), pdf, { flag: 'wx' })
  await copyFile(original, join(directory, name + '.json'), constants.COPYFILE_EXCL)
}

export async function guideReports(verifiedZip: string) {
  if (directory) {
    await copyFile(verifiedZip, join(directory, 'BlueDamLab-demo-reports.zip'), constants.COPYFILE_EXCL)
  }
}

export async function guideHandout(page: Page, mode: string) {
  if (!directory) return
  const pdf = await page.pdf({ format: 'A4', tagged: true })
  await writeFile(join(directory, 'BlueDamLab-' + mode + '.pdf'), pdf, { flag: 'wx' })
}
