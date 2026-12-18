const NO_VALUE = '—'

export function percent(value: number | null, language: string): string {
  if (value === null) return NO_VALUE
  return new Intl.NumberFormat(language, {
    style: 'percent',
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(value)
}

export function integer(value: number, language: string): string {
  return new Intl.NumberFormat(language).format(value)
}

export { NO_VALUE }

/** A material amount: whole kilos, rolls or units, with one decimal when there is one. */
export function amount(value: number, language: string): string {
  return new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(value)
}
