import { AxeBuilder } from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

const runShift = (page: Page) => page.getByRole('button', { name: /^(Run shift|Rodar turno)$/ })

async function startLevel(page: Page) {
  await page.goto('/')
  await page.getByRole('button', { name: /^(Start|Começar):/ }).click()
  await expect(page).toHaveURL(/\/games\/[a-f0-9]{12}$/)
  await expect(runShift(page)).toBeEnabled()
}

async function runShifts(page: Page, from: number, to: number) {
  for (let shift = from; shift <= to; shift++) {
    await runShift(page).click()
    await expect(page.getByText(new RegExp(`^${shift} (of|de) 6 `))).toBeVisible()
  }
}

async function expectGoodPage(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflow, 'horizontal scroll').toBeLessThanOrEqual(0)
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(
    violations
      .filter((violation) => ['serious', 'critical'].includes(violation.impact ?? ''))
      .map((violation) => `${violation.id}: ${violation.nodes.map((node) => node.html).join(' | ')}`),
  ).toEqual([])
}

test('the entry shows five levels, one of them open', async ({ page }) => {
  // criterion 14
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Pick a level' })).toBeVisible()
  await expect(page.getByText('1 / 5 available')).toBeVisible()
  await expect(page.getByRole('listitem')).toHaveCount(5)
  await expect(page.getByText('Locked', { exact: true })).toHaveCount(4)
  await expect(page.getByRole('button', { name: /^Start:/ })).toHaveCount(1)
})

test('play the level to the end', async ({ page }) => {
  // criteria 15 to 18
  await startLevel(page)
  await expect(page.getByText('Day 1 · Shift —')).toBeVisible()
  await expect(page.getByText('Not started')).toHaveCount(6)
  await expect(page.getByText('No open incidents.')).toBeVisible()

  await runShifts(page, 1, 3)
  await expect(page.getByText('Day 1 · Shift T3')).toBeVisible()
  await expect(page.locator('[data-status=ok]')).toHaveCount(6)
  await expect(page.getByText('No open incidents.')).toBeVisible()

  await runShifts(page, 4, 4)
  await expect(page.getByText('Day 2 · Shift T1')).toBeVisible()
  const incidents = page.getByRole('region', { name: 'Open incidents' })
  for (const text of ['INC-0001', 'D002-T1', 'L1-FLOW', 'L2-FLOW', 'Seal jam']) {
    await expect(incidents.getByText(text, { exact: true })).toBeVisible()
  }
  await expect(page.getByTestId('L1-FLOW')).toContainText('STOPPED')
  await expect(page.getByTestId('L2-FLOW')).toContainText('ALERT')
  await expect(page.locator('[data-status=ok]')).toHaveCount(4)

  await runShifts(page, 5, 6)
  await expect(page.getByText('No order')).toHaveCount(6)
  await expect(page.getByText('Level complete')).toBeVisible()
  await expect(runShift(page)).toBeDisabled()
})

test('the button waits for the shift and ignores a second click', async ({ page }) => {
  // criterion 16
  await startLevel(page)
  let requests = 0
  await page.route('**/shifts', async (route) => {
    requests++
    await new Promise((resolve) => setTimeout(resolve, 400))
    await route.continue()
  })
  await runShift(page).click()
  const busy = page.getByRole('button', { name: 'Running shift…' })
  await expect(busy).toBeDisabled()
  await busy.dispatchEvent('click')
  await expect(page.getByText('1 of 6 shifts run')).toBeVisible()
  expect(requests).toBe(1)
})

test('a reload keeps the game', async ({ page }) => {
  // criterion 19
  await startLevel(page)
  await runShifts(page, 1, 2)
  await page.reload()
  await expect(page.getByText('Day 1 · Shift T2')).toBeVisible()
})

test('an unknown game leads back to the levels', async ({ page }) => {
  // criterion 19
  await page.goto('/games/0123456789ab')
  await expect(page.getByRole('heading', { name: 'Game not found' })).toBeVisible()
  await page.getByRole('link', { name: 'Back to the levels' }).click()
  await expect(page.getByRole('heading', { name: 'Pick a level' })).toBeVisible()
})

test('an error keeps the screen and can be tried again', async ({ page }) => {
  // criterion 20
  await startLevel(page)
  await runShifts(page, 1, 1)
  await page.route('**/shifts', (route) => route.abort())
  await runShift(page).click()
  const alert = page.getByRole('alert')
  await expect(alert).toContainText('The factory server is not answering.')
  await expect(alert).toContainText('backend_unavailable')
  await expect(page.getByText('Day 1 · Shift T1')).toBeVisible()
  await expect(page.locator('[data-status=ok]')).toHaveCount(6)
  await page.unroute('**/shifts')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText('2 of 6 shifts run')).toBeVisible()
  await expect(alert).toHaveCount(0)
})

test('trying again does not run a shift twice when only the answer was lost', async ({ page }) => {
  // criterion 20
  await startLevel(page)
  await page.route('**/shifts', async (route) => {
    await route.fetch()
    await route.abort()
  })
  await runShift(page).click()
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText('1 of 6 shifts run')).toBeVisible()
})

test('the entry survives a server that is down', async ({ page }) => {
  // criterion 20
  await page.route('**/api/levels', (route) => route.abort())
  await page.goto('/')
  await expect(page.getByRole('alert')).toBeVisible()
  await page.unroute('**/api/levels')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText('1 / 5 available')).toBeVisible()
})

test('the language changes in place and is remembered', async ({ page }) => {
  // criterion 21
  await startLevel(page)
  await runShifts(page, 1, 1)
  await expect(page.getByTestId('L1')).toContainText(/\d\d\.\d%/)
  await page.getByRole('button', { name: 'PT-BR' }).click()
  await expect(page.getByText('Dia 1 · Turno T1')).toBeVisible()
  await expect(page.getByTestId('L1')).toContainText(/\d\d,\d%/)
  await expect(page.locator('html')).toHaveAttribute('lang', 'pt-BR')
  await page.reload()
  await expect(page.getByText('Dia 1 · Turno T1')).toBeVisible()
})

for (const [locale, heading, lang] of [
  ['pt-BR', 'Escolha uma fase', 'pt-BR'],
  ['de-DE', 'Pick a level', 'en'],
] as const) {
  test.describe(`browser in ${locale}`, () => {
    test.use({ locale })
    test('starts in the right language', async ({ page }) => {
      // criterion 21
      await page.goto('/')
      await expect(page.getByRole('heading', { name: heading })).toBeVisible()
      await expect(page.locator('html')).toHaveAttribute('lang', lang)
    })
  })
}

for (const locale of ['en-US', 'pt-BR']) {
  test.describe(`layout and accessibility in ${locale}`, () => {
    test.use({ locale })
    test('every state of the level', async ({ page }) => {
      // criteria 22, 23
      await page.goto('/')
      await expect(page.getByRole('listitem')).toHaveCount(5)
      await expectGoodPage(page)
      await startLevel(page)
      await expectGoodPage(page)
      await runShifts(page, 1, 4)
      await expectGoodPage(page)
      await runShifts(page, 5, 6)
      await expectGoodPage(page)
    })
  })
}

test('on a phone Run shift stays at the bottom and lines stack', async ({ page }, info) => {
  // criterion 22
  test.skip(info.project.name !== 'mobile')
  await startLevel(page)
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  await expect(runShift(page)).toBeInViewport()
  const first = await page.getByTestId('L1').boundingBox()
  const second = await page.getByTestId('L2').boundingBox()
  expect(second!.y).toBeGreaterThanOrEqual(first!.y + first!.height)
  const bar = await runShift(page).boundingBox()
  expect(second!.y + second!.height).toBeLessThanOrEqual(bar!.y)
})
