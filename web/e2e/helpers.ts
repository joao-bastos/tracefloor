import { AxeBuilder } from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'

export const runShift = (page: Page) => page.getByRole('button', { name: /^(Run shift|Rodar turno)$/ })

/** Boot existing Plain-view regression specs explicitly in Plain view (AD-030, criterion 3). */
export async function usePlainView(page: Page) {
  await page.addInitScript(() => {
    window.localStorage.setItem('tracefloor.view', 'plain')
  })
}

export async function startLevel(page: Page) {
  await page.goto('/')
  await page.getByRole('button', { name: /^(Start|Começar):/ }).click()
  await expect(page).toHaveURL(/\/games\/[a-f0-9]{12}$/)
  await expect(runShift(page)).toBeEnabled()
}

export async function runShifts(page: Page, from: number, to: number) {
  for (let shift = from; shift <= to; shift++) {
    await runShift(page).click()
    await expect(page.getByText(new RegExp(`^${shift} (of|de) 6 `))).toBeVisible()
  }
}

export async function expectGoodPage(page: Page) {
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
