import { expect, test } from '@playwright/test'
import { expectGoodPage, usePlainView } from './helpers'

test.beforeEach(async ({ page }) => {
  await usePlainView(page)
})

test('T2 station detail empty state, maintenance, pause, and T4 unconsumed lot + 404s', async ({
  page,
}) => {
  // criteria 33, 34, 35
  await page.goto('/')
  await page.getByRole('button', { name: 'Start sandbox' }).click()
  await expect(page).toHaveURL(/\/games\/[a-f0-9]{12}$/)
  const gameUrl = page.url()

  // Click StationBox on T1 -> T2 Station Detail before tick 1
  await page.getByTestId('L1-FLOW').click()
  await expect(page).toHaveURL(`${gameUrl}/stations/L1-FLOW`)
  await expect(page.getByText('No shifts recorded yet.').first()).toBeVisible()
  await expect(page.getByText('Tuned until shift 0')).not.toBeVisible()
  await expectGoodPage(page)

  // Reload preserves T2
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Flowpack Wrapper' })).toBeVisible()

  // Schedule maintenance and toggle line pause
  await page.getByLabel('Duration').selectOption('30')
  await page.getByRole('button', { name: 'Schedule maintenance' }).click()
  await expect(page.getByText('Maintenance: 30 min left')).toBeVisible()

  await page.getByRole('button', { name: 'Pause line' }).click()
  await expect(page.getByRole('button', { name: 'Resume line' })).toBeVisible()
  await page.getByRole('button', { name: 'Resume line' }).click()

  // Click active lot IdTag on T2 -> T4 Lot Trace (unconsumed empty state + segregate)
  await page.getByRole('link', { name: 'LOT-DOUGH-0011' }).click()
  await expect(page).toHaveURL(`${gameUrl}/lots/LOT-DOUGH-0011`)
  await expect(page.getByText('This lot has not been consumed yet.')).toBeVisible()
  await expectGoodPage(page)

  await page.getByRole('button', { name: 'Segregate lot' }).click()
  await page.getByRole('button', { name: 'Confirm segregate' }).click()
  await expect(page.getByText('Segregated', { exact: true })).toBeVisible()

  // 404 screens for unknown station and unknown lot
  await page.goto(`${gameUrl}/stations/L9-FLOW`)
  await expect(page.getByRole('heading', { name: 'Station not found' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Back to factory' })).toBeVisible()

  await page.goto(`${gameUrl}/lots/LOT-FILM-9999`)
  await expect(page.getByRole('heading', { name: 'Lot not found' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Back to PCP' })).toBeVisible()
})

test('T2 downtime classification and T4 film_lot_defect genealogy in EN and PT-BR', async ({
  page,
  request,
}) => {
  // criteria 33, 34, 35
  const created = await request.post('/api/games', {
    data: { level_id: 'film_lot_defect', seed: 42 },
  })
  const { game_id } = await created.json()
  for (let i = 0; i < 4; i++) {
    await request.post(`/api/games/${game_id}/shifts`)
  }

  // Open T2 L1-FLOW -> classify a jam_seal downtime event
  await page.goto(`/games/${game_id}/stations/L1-FLOW`)
  await expect(page.getByRole('heading', { name: 'Flowpack Wrapper' })).toBeVisible()
  const firstEvent = page.locator('[data-testid^="DT-"]').first()
  await expect(firstEvent).toBeVisible()
  await firstEvent.getByRole('combobox').selectOption('material_defect')
  await firstEvent.getByRole('textbox').fill('Defective film batch')
  await firstEvent.getByRole('button', { name: 'Save classification' }).click()
  await expect(firstEvent).toContainText('Material defect — Defective film batch')
  await expectGoodPage(page)

  // Navigate to PCP -> click LOT-FILM-0042 -> T4 Lot Trace with consumptions, downtime, INC-0001
  await page.getByRole('link', { name: 'PCP' }).click()
  const filmLotLink = page
    .getByTestId('LOT-FILM-0042')
    .locator('visible=true')
    .getByRole('link', { name: 'LOT-FILM-0042' })
  await filmLotLink.click()
  await expect(page).toHaveURL(`/games/${game_id}/lots/LOT-FILM-0042`)
  await expect(page.getByText('INC-0001')).toBeVisible()
  await expect(page.getByText('Seal jam').first()).toBeVisible()
  await expectGoodPage(page)

  // Switch to PT-BR and check accessibility + translations on T4 and back to T2
  await page.getByRole('button', { name: 'PT' }).click()
  await expect(page.getByRole('heading', { name: 'Genealogia do lote de Filme' })).toBeVisible()
  await expectGoodPage(page)

  await page.getByRole('link', { name: 'L2-FLOW' }).first().click()
  await expect(page).toHaveURL(`/games/${game_id}/stations/L2-FLOW`)
  await expect(page.getByRole('heading', { name: 'Embaladora Flowpack' })).toBeVisible()
  await expectGoodPage(page)
})
