import { expect, test, type Page, type Locator } from '@playwright/test'
import { execFileSync } from 'node:child_process'

// The other demo tests deliberately alter evidence. Use independent attempts here.
test.use({ baseURL: 'http://127.0.0.1:18777', viewport: { width: 390, height: 770 } })

function keyboard(page: Page) {
  const press = (key: string) => page.keyboard.press(key)
  const button = (name: string | RegExp) => page.getByRole('button', { name, exact: true })
  const main = page.getByRole('main')
  // Locator.press would focus the control even if no keyboard route exists.
  async function reach(target: Locator, limit = 18) {
    await expect(target).toBeVisible()
    for (let i = 0; i < limit; i++) {
      await press('Tab')
      if (await target.and(page.locator(':focus')).count()) break
    }
    await expect(target).toBeFocused()
    await expect(target).toBeInViewport()
  }
  async function enter(name: string | RegExp) {
    await reach(button(name))
    await press('Enter')
  }
  async function navigate(name: string | RegExp) {
    await enter(name)
    await expect(main).toBeFocused()
  }
  async function start(path: string) {
    await page.goto(path)
    await reach(page.getByRole('link', { name: 'Skip to case' }), 1)
    await press('Enter')
    await navigate(/^(Review|Open) evidence$/)
    await expect(main).toHaveAccessibleName(/Evidence/)
  }
  async function toggle(name: string | RegExp) {
    const box = page.getByRole('checkbox', { name, exact: true })
    await reach(box)
    const before = await box.isChecked()
    await press('Space')
    await expect(box).toBeChecked({ checked: !before })
  }
  async function download(name: string, scenario: string) {
    await reach(button(name))
    const [file] = await Promise.all([page.waitForEvent('download'), press('Enter')])
    expect(file.suggestedFilename()).toContain(scenario)
    const result = JSON.parse(execFileSync('python',
      ['-E', '-S', '-B', '../lab.py', 'review', await file.path(), '--compare', '--json'], { encoding: 'utf8' }))
    expect(result.comparison.matches).toBe(true)
    expect(result.score).toBe(100)
  }
  return { start, press, reach, enter, navigate, toggle, download, button }
}

test('Keyboard users can choose each incident card and return through the menu', async ({ page }) => {
  const { reach, press, button } = keyboard(page)
  await page.goto('/')
  const home = page.getByRole('heading', { name: 'Choose an incident' })
  for (const id of ['S3-003', 'IAM-001', 'TRAIL-001', 'KMS-001']) {
    await expect(home).toBeVisible()
    await reach(page.getByRole('link', { name: new RegExp(id) }), 6)
    await press('Enter')
    await expect(page).toHaveURL(new RegExp('/' + id.toLowerCase() + '$'))
    await reach(page.getByRole('link', { name: 'Skip to case' }), 1)
    await reach(button('Open menu'), 1)
    await press('Enter')
    await expect(button('Close menu')).toBeFocused()
    await reach(page.getByRole('link', { name: 'All incidents' }), 1)
    await press('Enter')
    await expect(home).toBeVisible()
  }
})

test('S3 keyboard recovery preserves focus through saves and exports a pass', async ({ page }) => {
  const { start, enter, navigate, button, download } = keyboard(page)
  await start('/s3-003')
  for (const name of [/EV-004/, /^r01 /]) {
    await enter(name)
    await expect(button(name)).toBeFocused()
    await expect(button(name)).toBeEnabled()
  }
  await navigate('Open recovery')
  await enter('Copy local-r01 as current')
  await expect(button('Copy local-r01 as current')).toBeFocused()
  await navigate('Check recovery')
  await download('Download report', 's3-003')
})

test('Audit keyboard review selects a receipt, edits coverage and exports a pass', async ({ page }) => {
  const { start, reach, navigate, press, toggle, download } = keyboard(page)
  await start('/trail-001')
  await reach(page.getByRole('radio', { name: /EV-100/ }))
  for (let i = 0; i < 3; i++) await press('ArrowDown')
  await expect(page.getByRole('radio', { name: /EV-103/ })).toBeChecked()
  await reach(page.getByRole('radio', { name: /misses object reads/ }))
  await press('Space')
  await navigate('Edit selectors')
  await toggle(/Object reads/)
  await navigate('Check coverage')
  await download('Download report', 'trail-001')
})

test('Backup key investigation works with the keyboard from the first receipt to the report', async ({ page }) => {
  const { start, reach, navigate, press, toggle, download } = keyboard(page)
  await start('/kms-001')
  const chooseThird = async (first: RegExp, third: RegExp) => {
    await reach(page.getByRole('radio', { name: first }))
    await press('ArrowDown')
    await press('ArrowDown')
    const selected = page.getByRole('radio', { name: third })
    await expect(selected).toBeChecked()
    await expect(selected).toBeFocused()
  }
  await chooseThird(/KR-101/, /KR-103/)
  await chooseThird(/Recovery .*Restore/, /Export .*Exporter/)
  await navigate('Edit grants')
  await toggle(/Require Kind/)
  await toggle(/Export grant/)
  await navigate('Check grants')
  await download('Download report', 'kms-001')
})

test('IAM keyboard investigation cites events, repairs grants and exports a pass', async ({ page }) => {
  const { start, reach, press, enter, button, toggle, navigate, download } = keyboard(page)
  await start('/iam-001')
  await reach(button(/CT-01/))
  await press('End')
  await press('ArrowUp')
  await enter('Use as evidence')
  async function skipDiagram(name: string) {
    await enter('Skip to ' + name)
    await expect(button(name)).toBeFocused()
    await press('Enter')
    await expect(page.getByRole('main')).toBeFocused()
  }
  await skipDiagram('Record findings')
  for (const cite of ['shift-handover', 'access-desk', 'Cite CM-02', 'Cite CM-03']) await toggle(cite)
  await skipDiagram('Edit permissions')
  await toggle('shift-handover / Publish release')
  await toggle('shift-handover / Update register')
  await toggle('Release operator / access-desk')
  await reach(page.getByRole('radio', { name: /Test only/ }))
  await press('ArrowDown')
  await expect(page.getByRole('radio', { name: /Recheck every/ })).toBeChecked()
  await navigate('Validate changes')
  await reach(page.getByText('Export and print'))
  await press('Enter')
  await download('Report', 'iam-001')
})
