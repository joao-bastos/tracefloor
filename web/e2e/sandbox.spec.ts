import { expect, test } from '@playwright/test'
import { expectGoodPage, usePlainView } from './helpers'

test.beforeEach(async ({ page }) => {
  await usePlainView(page)
})

test('start 24h sandbox, step ticks, play/pause, and finish shift', async ({ page }) => {
  // criteria 11, 12
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '24h Sandbox Mode' })).toBeVisible()
  await page.getByLabel('Seed (optional)').fill('-5')
  await page.getByRole('button', { name: 'Start sandbox' }).click()
  await expect(page.getByRole('alert')).toContainText('0 or higher')
  await page.getByLabel('Seed (optional)').fill('12')
  await page.getByRole('button', { name: 'Start sandbox' }).click()

  await expect(page).toHaveURL(/\/games\/[a-f0-9]{12}$/)
  await expect(page.getByText('Day 1 · Shift —')).toBeVisible()
  await expect(page.getByText('06:00 · 0 / 480 min')).toBeVisible()
  await expect(page.getByText('Continuous 24h · 0 shifts completed')).toBeVisible()

  await page.getByRole('button', { name: '+15m' }).click()
  await expect(page.getByText('Day 1 · Shift T1')).toBeVisible()
  await expect(page.getByText('06:15 · 15 / 480 min')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Finish shift' })).toBeVisible()

  await page.getByRole('button', { name: '+1h' }).click()
  await expect(page.getByText('07:15 · 75 / 480 min')).toBeVisible()

  // Switch speed to 5x, press Play, observe clock advancing, then Pause.
  await page.getByRole('button', { name: '5x' }).click()
  await page.getByRole('button', { name: 'Play' }).click()
  await expect(page.getByRole('button', { name: 'Pause', exact: true })).toBeVisible()
  await expect(page.getByText('07:15 · 75 / 480 min')).not.toBeVisible()
  await page.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Play' })).toBeVisible()

  await page.getByRole('button', { name: 'Finish shift' }).click()
  await expect(page.getByText('Continuous 24h · 1 shifts completed')).toBeVisible()

  await expectGoodPage(page)
})

test('sandbox layout and accessibility in pt-BR', async ({ page }) => {
  // criteria 11, 12
  await page.goto('/')
  await page.getByRole('button', { name: 'PT-BR' }).click()
  await expect(page.getByRole('heading', { name: 'Modo Sandbox 24h' })).toBeVisible()
  await expectGoodPage(page)
  await page.getByRole('button', { name: 'Iniciar sandbox' }).click()
  await expect(page).toHaveURL(/\/games\/[a-f0-9]{12}$/)
  await page.getByRole('button', { name: '+15m' }).click()
  await expect(page.getByText('06:15 · 15 / 480 min')).toBeVisible()
  await expectGoodPage(page)
})
