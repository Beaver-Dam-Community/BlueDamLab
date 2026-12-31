import { expect, test } from '@playwright/test'

// No shared attempts are edited by these checks. The picker has a separate server.
test.use({ baseURL: 'http://127.0.0.1:18774', viewport: { width: 390, height: 800 } })

test('The dashboard keeps the first row usable and shows all four cards on laptops', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  const cards = page.locator('a.incident-entry')
  await expect(cards).toHaveCount(4)
  await page.evaluate(() => document.fonts.ready)
  for (const [width, height] of [[320, 568], [390, 780], [761, 640], [800, 600], [1024, 640], [1280, 720]]) {
    await page.setViewportSize({ width, height })
    await page.evaluate(() => window.scrollTo(0, 0))
    const columns = width < 761 ? 1 : width < 1200 ? 2 : 4
    for (let index = 0; index < 4; index++) {
      const start = cards.nth(index).locator('.incident-open')
      if (index >= columns) await start.scrollIntoViewIfNeeded()
      await expect(start).toBeInViewport({ ratio: 1 })
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
})

test('Each briefing offers an unobstructed first action before scrolling', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  for (const path of ['iam-001', 's3-003', 'trail-001', 'kms-001']) {
    await page.goto('/' + path)
    const action = page.getByRole('button', { name: /^(Open|Review) evidence$/ })
    await expect(action).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    for (const [width, height] of [[1280, 720], [1024, 640], [390, 780], [320, 568]]) {
      await page.setViewportSize({ width, height })
      await page.evaluate(() => window.scrollTo(0, 0))
      await expect(action).toBeInViewport({ ratio: 1 })
      expect(await action.evaluate(el => {
        const r = el.getBoundingClientRect()
        return [r.top + 3, r.bottom - 3].every(y => el.contains(document.elementFromPoint(r.x + r.width / 2, y)))
      })).toBe(true)
    }
    await action.click()
    await expect(page.locator('#main')).toBeFocused()
    await expect(page.locator('#main')).toHaveAccessibleName(/Evidence/)
  }
})

for (const { path, api, title, hints } of [
  {
    path: 'iam-001', api: 'incident', title: 'IAM practice guide',
    hints: [
      ['Briefing', 'What should each desk be able to do?'],
      ['Evidence', 'Which request needs a closer look?'],
      ['Findings', 'Which records support my finding?'],
      ['Remediation', 'Why might an extra permission remain?'],
      ['Debrief', 'How do I check both sides of the repair?'],
    ],
  },
  {
    path: 's3-003', api: 'recovery', title: 'S3 recovery guide',
    hints: [
      ['Briefing', 'What does dispatch read?'],
      ['Evidence', 'Which save should I investigate?'],
      ['Recovery', 'How do I make a new version current?'],
      ['Debrief', 'Why can a working file still lose points?'],
    ],
  },
  {
    path: 'trail-001', api: 'trail', title: 'Audit practice guide',
    hints: [
      ['Briefing', 'Which operations need a record?'],
      ['Evidence', 'Which omission needs attention?'],
      ['Selectors', 'What does the prefix match?'],
      ['Debrief', 'What does this check prove?'],
    ],
  },
  {
    path: 'kms-001', api: 'kms', title: 'Backup key practice guide',
    hints: [
      ['Briefing', 'What does the key protect?'],
      ['Evidence', 'Which read needs an explanation?'],
      ['Grants', 'Can two grants allow one job?'],
      ['Debrief', 'What does a fresh batch prove?'],
    ],
  },
]) {
  test(path + ' hints reopen at the current step without choosing answers or grading', async ({ page }) => {
    const posts: string[] = []
    page.on('request', req => {
      if (req.method() === 'POST') posts.push(req.url())
    })
    await page.goto('/' + path)
    const snapshot = async () => {
      const { observation, ...saved } = await (await page.request.get('/api/' + api)).json()
      return saved
    }
    const before = await snapshot()
    const button = (name: string) => page.getByRole('button', { name, exact: true })
    const open = button('Open menu')
    const help = button('Practice guide')
    const guide = page.getByRole('dialog', { name: title })
    const body = guide.getByRole('region', { name: 'Practice tips and scoring' })
    const back = button('Back to case')
    for (const [step, question] of hints) {
      const mobile = step !== 'Debrief'
      await page.setViewportSize(mobile ? { width: 320, height: 568 } : { width: 1024, height: 640 })
      if (mobile) await open.click()
      await page.locator('nav').getByRole('button', { name: step }).click()
      if (mobile) await open.click()
      await help.click()
      await expect(button('Close guide')).toBeFocused()
      await expect(body).toHaveJSProperty('scrollTop', 0)
      await expect(body.getByText(question)).toBeInViewport({ ratio: 1 })
      await expect(body).toContainText('Local practice saves')
      await expect(body).not.toContainText(/r0[1-3]|EV-/)
      if (step === 'Remediation') {
        await expect(body).toContainText('Five categories · 100 points')
        const toggle = body.getByText('Try two sample grants')
        await toggle.press('Enter')
        const result = body.getByRole('status')
        await expect(result).toContainText('2 grants')
        for (const [policy, text] of [
          ['Packing', 'Relief still allows printing'], ['Relief', 'Printing blocked'],
          ['Packing', 'Packing still allows printing'], ['Relief', '2 grants'],
        ]) {
          const grant = body.getByRole('checkbox', { name: policy + ' policy' })
          await grant.press('Space')
          await expect(grant).toBeFocused()
          await expect(result).toContainText(text)
          await expect(result).toBeInViewport({ ratio: 1 })
        }
        for (const level of ['Hard', 'Medium']) {
          await body.getByRole('button', { name: level }).click()
          await expect(body.getByText(level + ' investigation')).toBeVisible()
          await expect(body.getByText(question)).toHaveCount(0)
          await expect(toggle).toHaveCount(0)
        }
        await body.getByRole('button', { name: 'Easy' }).click()
        await expect(body.getByText(question)).toBeVisible()
      } else {
        await expect(body.getByText('Try two sample grants')).toHaveCount(0)
      }
      if (step === 'Recovery') {
        await expect(body).toContainText('Seven checks · 100 points')
        const sample = body.getByRole('list', { name: 'Sample versions' })
        await body.getByText('Try a sample copy').press('Enter')
        for (const [label, count, text] of [
          ['Choose v1', 2, 'still return locker 3 from v2'],
          ['Copy v1 as current', 3, 'return locker 7 from v3'],
          ['Reset sample', 2, 'normal read returns locker 3'],
        ] as const) {
          await button(label).press('Enter')
          await expect(sample.getByRole('listitem')).toHaveCount(count)
          await expect(sample.getByText('Current')).toHaveCount(1)
          await expect(body.getByRole('status')).toContainText(text)
          await expect(body.getByRole('status')).toBeInViewport({ ratio: 1 })
          await expect(body.getByRole('button')).toBeFocused()
        }
      } else {
        await expect(body.getByText('Try a sample copy')).toHaveCount(0)
      }
      if (api === 'kms' && (step === 'Evidence' || step === 'Grants')) {
        await expect(body).toContainText('Eight checks · 100 points')
        await expect(body).not.toContainText('KR-')
        await body.getByText('Try a sample context').press('Enter')
        const result = body.getByRole('status')
        await expect(result).toContainText('Opened.')
        for (const [name, outcome] of [
          [/Use Equals/, 'Denied.'], [/Omit Tile/, 'Context mismatch.'],
          [/Store an extra Tile/, 'Opened.'], [/Store an extra Tile/, 'Context mismatch.'],
          [/Omit Tile/, 'Denied.'], [/Use Equals/, 'Opened.'],
        ] as const) {
          await body.getByRole('checkbox', { name }).press('Space')
          await expect(result).toContainText(outcome)
        }
      } else {
        await expect(body.getByText('Try a sample context')).toHaveCount(0)
      }
      if (step === 'Selectors') {
        await expect(body).toContainText('Eight checks · 100 points')
        await expect(body).not.toContainText('arn:aws:')
        await body.getByText('Try a sample prefix').click()
        const sample = body.getByLabel('Sample key prefix')
        for (const [value, count] of [['ready', 3], ['ready/east/', 1], ['ready/', 2]] as const) {
          await sample.selectOption(value)
          await expect(body.getByRole('status')).toContainText(count + ' of 3 included')
          await expect(body.locator('mark')).toHaveCount(count)
          await expect(body.getByRole('status')).toBeInViewport({ ratio: 1 })
          await expect(sample).toBeInViewport({ ratio: 1 })
        }
      } else {
        await expect(body.getByText('Try a sample prefix')).toHaveCount(0)
      }
      expect(await body.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
      await body.focus()
      await page.keyboard.press('End')
      if (mobile) await expect(body).not.toHaveJSProperty('scrollTop', 0)
      await expect(back).toBeInViewport({ ratio: 1 })
      if (step === 'Evidence') await page.keyboard.press('Escape')
      else await back.click()
      await expect(mobile ? open : help).toBeFocused()
    }
    expect(posts).toEqual([])
    expect(await snapshot()).toEqual(before)
  })
}

for (const route of ['iam-001', 's3-003', 'trail-001', 'kms-001']) {
  test(route + ' keeps keyboard focus in the mobile menu and restores it on close', async ({ page }) => {
    await page.goto('/' + route)
    const open = page.getByRole('button', { name: 'Open menu' })
    const close = page.getByRole('button', { name: 'Close menu' })
    const menu = page.getByRole('dialog', { name: 'Incident menu' })
    const main = page.locator('#main')
    await open.focus()
    await page.keyboard.press('Enter')
    await expect(close).toBeFocused()
    await expect(menu).toBeVisible()
    await expect(page.locator('.workspace')).toHaveJSProperty('inert', true)
    await page.keyboard.press('Shift+Tab')
    await expect(menu.getByRole('button', { name: 'Restart lab' })).toBeFocused()
    await page.keyboard.press('Tab')
    await expect(close).toBeFocused()
    await page.keyboard.press('Escape')
    await expect(open).toBeFocused()
    await expect(menu).toBeHidden()
    await open.click()
    await close.click()
    await expect(open).toBeFocused()
    await open.click()
    await page.mouse.click(350, 520)
    await expect(open).toBeFocused()
    await open.click()
    await menu.getByRole('button', { name: /Evidence/ }).click()
    await expect(main).toBeFocused()
    await expect(page.locator('.crumb strong')).toHaveText('Evidence')
    await open.click()
    await menu.getByRole('button', { name: 'Restart lab' }).click()
    await expect(menu).toBeHidden()
    await page.getByRole('button', { name: 'Cancel', exact: true }).click()
    await expect(open).toBeFocused()
    await expect(page.locator('.crumb strong')).toHaveText('Evidence')
  })

  test(route + ' returns from desktop dialogs to their menu buttons', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 720 })
    await page.goto('/' + route)
    for (const name of ['Practice guide', 'Restart lab']) {
      const opener = page.getByRole('button', { name, exact: true })
      await expect(opener).toHaveAttribute('aria-haspopup', 'dialog')
      await opener.click()
      await expect(page.getByRole('dialog')).toBeVisible()
      await page.keyboard.press('Escape')
      await expect(page.getByRole('dialog')).toBeHidden()
      await expect(opener).toBeFocused()
    }
  })

  test(route + ' stays interactive after rotating to a wider screen', async ({ page }) => {
    await page.goto('/' + route)
    const open = page.getByRole('button', { name: 'Open menu' })
    await open.click()
    await expect(page.getByRole('button', { name: 'Close menu' })).toBeVisible()
    await page.setViewportSize({ width: 1024, height: 720 })
    await expect(page.locator('.workspace')).toHaveJSProperty('inert', false)
    await expect(page.locator('aside')).not.toHaveAttribute('role', 'dialog')
    await expect(page.locator('nav [aria-current]')).toBeFocused()
    await page.setViewportSize({ width: 320, height: 700 })
    await expect(page.locator('aside')).toBeHidden()
    await expect(open).toBeFocused()
    await expect(page.locator('#main')).toBeVisible()
    await page.setViewportSize({ width: 1280, height: 720 })
    await expect(page.locator('nav [aria-current]')).toBeFocused()
    await page.locator('#main').focus()
    await page.setViewportSize({ width: 390, height: 760 })
    await expect(page.locator('#main')).toBeFocused()
  })
}
