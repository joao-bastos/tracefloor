import { expect, test, type Page } from '@playwright/test'
import { expectGoodPage, runShifts, startLevel, usePlainView } from './helpers'

test.beforeEach(async ({ page }) => {
  await usePlainView(page)
})

/** A lot is a table row on a desktop and a list item on a phone: take the one on screen. */
const lot = (page: Page, lotId: string) => page.getByTestId(lotId).filter({ visible: true })

/** On a phone one queue shows at a time: pick its line's tab first. */
async function queue(page: Page, line: string) {
  const tab = page.getByRole('button', { name: `Line ${line.slice(1)}`, exact: true })
  if (await tab.isVisible()) await tab.click()
  return page.getByTestId(`queue-${line}`)
}

async function openPcp(page: Page) {
  await page.getByRole('navigation').getByRole('link', { name: 'PCP' }).click()
  await expect(page).toHaveURL(/\/games\/[a-f0-9]{12}\/pcp$/)
  await expect(lot(page, 'LOT-FILM-0042')).toBeVisible()
}

async function openFactory(page: Page) {
  await page.getByRole('navigation').getByRole('link', { name: /^(Factory|Fábrica)$/ }).click()
}

async function planOrder(page: Page, line: string, quantity: string) {
  await page.getByLabel('Line', { exact: true }).selectOption(line)
  await page.getByLabel('Quantity (packs)').fill(quantity)
  await page.getByRole('button', { name: 'Plan order' }).click()
}

test('the PCP shows each line queue and the lots', async ({ page }) => {
  // criteria 34, 36
  await startLevel(page)
  await openPcp(page)
  await expect(page.getByRole('heading', { name: 'Production planning (PCP)' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'PCP' })).toHaveAttribute('aria-current', 'page')
  for (const [line, orders] of [
    ['L1', ['PO-0001', 'PO-0002', 'PO-0003', 'PO-0004']],
    ['L2', ['PO-0005', 'PO-0006', 'PO-0007', 'PO-0008']],
  ] as const) {
    const items = (await queue(page, line)).getByRole('listitem')
    await expect(items).toHaveText(orders.map((id) => new RegExp(id)))
    await expect(items.first()).toContainText('Planned')
    await expect(items.first()).toContainText('Produced 0 / 40,000')
  }
  // The level's orders set up the problem: they cannot be cancelled.
  await expect(page.getByRole('button', { name: /^Cancel/ })).toHaveCount(0)
  await expect(page.locator('[data-testid^="LOT-"]').filter({ visible: true })).toHaveCount(30)
  await expect(lot(page, 'LOT-FILM-0042')).toContainText('Released')
  await expect(lot(page, 'LOT-FILM-0042')).toContainText('2 of 2 rolls')
})

test('plan an order, fix a wrong quantity and cancel it', async ({ page }) => {
  // criteria 35, 36
  await startLevel(page)
  await openPcp(page)
  await page.getByLabel('SKU').selectOption('SKU-MOR')
  await planOrder(page, 'L2', '0')
  const quantity = page.getByLabel('Quantity (packs)')
  await expect(quantity).toHaveAttribute('aria-invalid', 'true')
  await expect(quantity).toHaveAccessibleDescription('Enter a whole number of packs above 0.')
  await expect(quantity).toHaveValue('0')
  await expect(page.getByLabel('SKU')).toHaveValue('SKU-MOR')
  await expect(page.getByLabel('Line', { exact: true })).toHaveValue('L2')

  await quantity.fill('12000')
  await page.getByRole('button', { name: 'Plan order' }).click()
  const line2 = (await queue(page, 'L2')).getByRole('listitem')
  await expect(line2).toHaveCount(5)
  await expect(line2.last()).toContainText('PO-0009')
  await expect(line2.last()).toContainText('SKU-MOR')
  await expect(line2.last()).toContainText('Produced 0 / 12,000')
  await expect(quantity).not.toHaveAttribute('aria-invalid')
  await expect(page.getByRole('status')).toContainText('PO-0009 planned on L2.')

  await page.getByRole('button', { name: 'Cancel PO-0009' }).click()
  await expect(line2).toHaveCount(4)
  await expect(page.getByTestId('PO-0009')).toHaveCount(0)
})

test('the plan drives the next shifts', async ({ page }) => {
  // criteria 28, 32, 33
  await startLevel(page)
  await runShifts(page, 1, 4)
  await openPcp(page)
  await expect(page.getByTestId('PO-0004')).toContainText('Completed')
  await expect(lot(page, 'LOT-FILM-0042')).toContainText('Consumed')
  await expect(lot(page, 'LOT-FILM-0043')).toContainText('Released')
  await planOrder(page, 'L1', '20000')
  await expect(page.getByTestId('PO-0009')).toContainText('Planned')

  await openFactory(page)
  await runShifts(page, 5, 5)
  await expect(page.getByTestId('L1').locator('[data-status=ok]')).toHaveCount(3)
  await expect(page.getByTestId('L2').getByText('No order')).toHaveCount(3)

  await openPcp(page)
  await expect(page.getByTestId('PO-0009')).toContainText('Completed')
  await expect(page.getByTestId('PO-0009')).toContainText('Produced 20,000 / 20,000')
  await expect(lot(page, 'LOT-FILM-0043')).toContainText('In use')
})

test('a finished level takes no more orders', async ({ page }) => {
  // criteria 27, 18
  await startLevel(page)
  await runShifts(page, 1, 6)
  await openPcp(page)
  await expect(page.getByText('The level is complete: there are no shifts left')).toBeVisible()
  await expect(page.getByLabel('Quantity (packs)')).toBeDisabled()
})

test('a line with no orders says so', async ({ page }) => {
  // criterion 34
  await startLevel(page)
  await page.route('**/orders', (route) => route.fulfill({ json: [] }))
  await openPcp(page)
  await expect((await queue(page, 'L1')).getByText('No orders planned')).toBeVisible()
  await expect((await queue(page, 'L2')).getByText('No orders planned')).toBeVisible()
})

test('a failed request keeps what was typed and can be tried again', async ({ page }) => {
  // criteria 20, 37
  await startLevel(page)
  await openPcp(page)
  await page.route('**/orders', (route) =>
    route.request().method() === 'POST' ? route.abort() : route.fallback(),
  )
  await planOrder(page, 'L1', '500')
  const alert = page.getByRole('alert')
  await expect(alert).toContainText('The factory server is not answering.')
  await expect(alert).toContainText('backend_unavailable')
  await expect(page.getByLabel('Quantity (packs)')).toHaveValue('500')
  await expect((await queue(page, 'L1')).getByRole('listitem')).toHaveCount(4)
  await page.unroute('**/orders')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(alert).toHaveCount(0)
  await page.getByRole('button', { name: 'Plan order' }).click()
  await expect((await queue(page, 'L1')).getByRole('listitem')).toHaveCount(5)
})

test('the PCP of an unknown game leads back to the levels', async ({ page }) => {
  // criteria 19, 37
  await page.goto('/games/0123456789ab/pcp')
  await expect(page.getByRole('heading', { name: 'Game not found' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Back to the levels' })).toBeVisible()
})

test('the PCP changes language in place', async ({ page }) => {
  // criteria 21, 37
  await startLevel(page)
  await runShifts(page, 1, 1)
  await openPcp(page)
  await expect(lot(page, 'LOT-DOUGH-0011')).toContainText('In use')
  await expect(lot(page, 'LOT-DOUGH-0011')).toContainText('of 6,000 kg')
  await page.getByRole('button', { name: 'PT-BR' }).click()
  await expect(page.getByRole('heading', { name: 'Planejamento da produção (PCP)' })).toBeVisible()
  await expect(lot(page, 'LOT-DOUGH-0011')).toContainText('de 6.000 kg')
  await expect(lot(page, 'LOT-DOUGH-0011')).toContainText('Em uso')
  await expect(page.getByTestId('PO-0001')).toContainText('Concluída')
  await expect(page.getByTestId('PO-0002')).toContainText('Em produção')
})

test('on a phone the queues are tabs and the lots a list', async ({ page }, info) => {
  // criteria 22, 37 (web/DESIGN.md: PCP at 390 px)
  test.skip(info.project.name !== 'mobile')
  await startLevel(page)
  await openPcp(page)
  const [first, second] = [page.getByTestId('queue-L1'), page.getByTestId('queue-L2')]
  await expect(page.getByRole('button', { name: 'Line 1', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(first).toBeVisible()
  await expect(second).toBeHidden()
  await page.getByRole('button', { name: 'Line 2', exact: true }).click()
  await expect(first).toBeHidden()
  await expect(second).toBeVisible()
  await expect(page.getByRole('table')).toBeHidden()
  await expect(page.getByRole('list').filter({ has: lot(page, 'LOT-FILM-0042') })).toBeVisible()
})

for (const locale of ['en-US', 'pt-BR']) {
  test.describe(`PCP layout and accessibility in ${locale}`, () => {
    test.use({ locale })
    test('every state of the PCP', async ({ page }) => {
      // criteria 22, 23, 37
      await startLevel(page)
      await page.goto(`${page.url()}/pcp`)
      await expect(lot(page, 'LOT-FILM-0042')).toBeVisible()
      await expectGoodPage(page)
      await page.getByRole('button', { name: /^(Plan order|Planejar ordem)$/ }).click()
      await expect(page.locator('[aria-invalid=true]')).toHaveCount(1)
      await expectGoodPage(page)
      await page.locator('input[type=number]').fill('5000')
      await page.getByRole('button', { name: /^(Plan order|Planejar ordem)$/ }).click()
      await expect(page.getByTestId('PO-0009')).toBeVisible()
      await expectGoodPage(page)
    })
  })
}
