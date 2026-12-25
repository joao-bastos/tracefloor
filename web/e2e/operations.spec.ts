import { expect, test } from '@playwright/test'
import { expectGoodPage, usePlainView } from './helpers'

test.beforeEach(async ({ page }) => {
  await usePlainView(page)
})

test('pause/resume line, receive/allocate/segregate lot, toggle replenish, reorder queue', async ({
  page,
}) => {
  // criterion 30
  await page.goto('/')
  await page.getByRole('button', { name: 'Start sandbox' }).click()
  await expect(page).toHaveURL(/\/games\/[a-f0-9]{12}$/)

  // Pause L1 and verify paused badge + tick shows paused status.
  const l1 = page.getByTestId('L1')
  await l1.getByRole('button', { name: 'Pause line' }).click()
  await expect(l1.getByRole('button', { name: 'Resume line' })).toBeVisible()
  await page.getByRole('button', { name: '+15m' }).click()
  await expect(page.getByTestId('L1-FORM')).toContainText('Paused')
  await l1.getByRole('button', { name: 'Resume line' }).click()
  await expect(l1.getByRole('button', { name: 'Pause line' })).toBeVisible()
  await expectGoodPage(page)

  // Open PCP -> test Auto-replenish toggle, Receive lot, Allocate lot, Segregate lot, Reorder.
  await page.getByRole('link', { name: 'PCP' }).click()
  await page.getByRole('button', { name: 'Auto-replenish: On' }).click()
  await expect(page.getByRole('button', { name: 'Auto-replenish: Off' })).toBeVisible()

  await page.getByRole('button', { name: 'Receive lot' }).click()
  await page.getByRole('button', { name: 'Confirm receipt' }).click()
  const newDough = page.getByTestId('LOT-DOUGH-0017').locator('visible=true')
  await expect(newDough).toBeVisible()

  await page.getByLabel('Allocated Dough lot for L1').selectOption('LOT-DOUGH-0017')
  await expect(newDough).toContainText('L1')

  // Segregate LOT-FILM-0041 with visible confirmation.
  const lotRow = page.getByTestId('LOT-FILM-0041').locator('visible=true')
  await lotRow.getByRole('button', { name: 'Segregate LOT-FILM-0041' }).click()
  await lotRow.getByRole('button', { name: 'Confirm segregate' }).click()
  await expect(lotRow).toContainText('Segregated')

  // Reorder PO-0002 up in L1 queue.
  await page.getByRole('button', { name: 'Move PO-0002 up' }).click()
  const l1Items = page.getByTestId('queue-L1').getByRole('listitem')
  await expect(l1Items.first()).toContainText('PO-0002')

  await expectGoodPage(page)
})
