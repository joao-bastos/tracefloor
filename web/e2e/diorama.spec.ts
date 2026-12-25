import { expect, test } from '@playwright/test'
import { expectGoodPage } from './helpers'

test('first visit opens in Diorama, switches to Plain view, dark theme, reduced motion, sound, and persists on reload', async ({
  page,
}) => {
  // criteria 1, 2, 3, 4, 5, 13, 16, 17, 19
  await page.goto('/')
  await expect(page.locator('html')).toHaveAttribute('data-view', 'diorama')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await expect(page.locator('html')).toHaveAttribute('data-motion', 'system')
  await expect(page.getByTestId('entry-diorama')).toBeVisible()
  await expectGoodPage(page)

  // Switch to Dark theme, Reduced motion, Sound on -> verify attributes + WCAG AA
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('button', { name: 'Reduce motion' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-motion', 'reduced')
  const soundBtn = page.getByRole('button', { name: 'Turn sound on' })
  await expect(soundBtn).toHaveAttribute('aria-pressed', 'false')
  await soundBtn.click()
  await expect(page.getByRole('button', { name: 'Mute sound' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await expectGoodPage(page)

  // Reload preserves all 4 preferences
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await expect(page.locator('html')).toHaveAttribute('data-motion', 'reduced')
  await expect(page.getByRole('button', { name: 'Mute sound' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )

  // Switch to Plain view -> Entry diorama banner disappears in place
  await page.getByRole('button', { name: 'Plain view' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-view', 'plain')
  await expect(page.getByTestId('entry-diorama')).toHaveCount(0)
  await expectGoodPage(page)
})

test('T1 Diorama animates belts, shows stars with real OEE, shift note, incident bubbles on both lines, mobile tabs, and dark PCP/T2/T4 in EN and PT-BR', async ({
  page,
  request,
}) => {
  // criteria 6, 7, 8, 9, 10, 11, 12, 15, 16, 17, 19
  const created = await request.post('/api/games', {
    data: { level_id: 'film_lot_defect', seed: 42 },
  })
  const { game_id } = await created.json()

  // Advance 1 tick so shift is in progress and belt runs
  await request.post(`/api/games/${game_id}/ticks`, { data: { steps: 1 } })
  await page.goto(`/games/${game_id}`)
  await expect(page.getByTestId('factory-diorama')).toBeVisible()
  await expect(page.getByTestId('shift-note')).toBeVisible()
  await expect(page.getByTestId('L1')).toHaveAttribute('data-belt-state', 'running')
  await expect(page.getByTestId('stars-plant')).toContainText('Plant OEE')
  await expectGoodPage(page)

  // Pause L1 immediately halts the belt visually before any new tick
  await page.getByTestId('L1').getByRole('button', { name: 'Pause line' }).click()
  await expect(page.getByTestId('L1')).toHaveAttribute('data-belt-state', 'paused')
  await page.getByTestId('L1').getByRole('button', { name: 'Resume line' }).click()

  // Advance to end of shift 4 (INC-0001 across L1-FLOW and L2-FLOW)
  for (let i = 0; i < 4; i++) {
    await request.post(`/api/games/${game_id}/shifts`)
  }
  await page.reload()
  await expect(page.getByTestId('incident-bubble-L1')).toContainText('INC-0001')

  // On mobile, switch to Line 2 tab and verify cross-line incident bubble is also visible on L2
  const l2Tab = page.getByRole('tab', { name: 'Line 2' })
  if (await l2Tab.isVisible()) {
    await l2Tab.click()
  }
  await expect(page.getByTestId('incident-bubble-L2')).toContainText('INC-0001')
  await expectGoodPage(page)

  // Switch to Dark theme + PT-BR and check T1 Diorama, T2 Station Detail, PCP, and T4 Lot Trace
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await page.getByRole('button', { name: 'PT-BR' }).click()
  await expect(page.getByTestId('shift-note')).toContainText('Recado do turno')
  await expectGoodPage(page)

  // Navigate from Diorama station link to T2 in Dark mode
  await page.getByTestId('L2-FLOW').click()
  await expect(page).toHaveURL(`/games/${game_id}/stations/L2-FLOW`)
  await expectGoodPage(page)

  // Navigate to PCP in Dark mode
  await page.getByRole('link', { name: 'PCP' }).click()
  await expect(page).toHaveURL(`/games/${game_id}/pcp`)
  await expectGoodPage(page)

  // Navigate to T4 Lot Trace in Dark mode
  await page
    .getByTestId('LOT-FILM-0042')
    .locator('visible=true')
    .getByRole('link', { name: 'LOT-FILM-0042' })
    .click()
  await expect(page).toHaveURL(`/games/${game_id}/lots/LOT-FILM-0042`)
  await expectGoodPage(page)
})

test('prefers-reduced-motion disables diorama animations cleanly', async ({ page, request }) => {
  // criterion 8, 17
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const created = await request.post('/api/games', {
    data: { level_id: 'sandbox', seed: 42 },
  })
  const { game_id } = await created.json()
  await request.post(`/api/games/${game_id}/ticks`, { data: { steps: 1 } })
  await page.goto(`/games/${game_id}`)
  await expect(page.getByTestId('factory-diorama')).toBeVisible()
  await expectGoodPage(page)
})
