import { expect, test } from '@playwright/test'
import { expectGoodPage, startLevel, usePlainView } from './helpers'

test.beforeEach(async ({ page }) => {
  await usePlainView(page)
})

test('create and edit SKU recipes in PCP and plan order with new SKU', async ({ page }) => {
  // criterion 18
  await startLevel(page)
  await page.getByRole('link', { name: 'PCP' }).click()
  await expect(page.getByRole('heading', { name: 'Products & Recipes' })).toBeVisible()
  await expect(page.getByTestId('recipe-SKU-CHOC')).toBeVisible()

  await page.getByRole('button', { name: 'New product' }).click()
  await page.getByLabel('Product code').fill('SKU-LIMAO')
  await page.getByLabel('Product name').fill('Lemon Cookie')
  await page.getByLabel('Ideal rate (packs/min)').fill('80')
  await page.getByLabel('Setup (min)').fill('20')
  await page.getByRole('button', { name: 'Create product' }).click()

  await expect(page.getByTestId('recipe-SKU-LIMAO')).toBeVisible()
  await expect(page.getByTestId('recipe-SKU-LIMAO')).toContainText('Lemon Cookie')

  // New SKU immediately available in Plan order selector.
  await page.getByLabel('SKU').selectOption('SKU-LIMAO')
  await page.getByLabel('Quantity (packs)').fill('2500')
  await page.getByRole('button', { name: 'Plan order' }).click()
  await expect(page.getByTestId('PO-0009')).toContainText('SKU-LIMAO')

  // Edit existing recipe.
  await page.getByRole('button', { name: 'Edit Lemon Cookie' }).click()
  const editCard = page.getByTestId('recipe-SKU-LIMAO')
  await editCard.getByLabel('Product name').fill('Lime Cookie')
  await editCard.getByRole('button', { name: 'Save recipe' }).click()
  await expect(editCard).toContainText('Lime Cookie')

  await expectGoodPage(page)
})
