import { expect, test } from 'vitest'
import { integer, percent } from './format'

test('numbers follow the language', () => {
  expect(percent(0.714, 'en')).toBe('71.4%')
  expect(percent(0.714, 'pt-BR')).toBe('71,4%')
  expect(integer(45093, 'en')).toBe('45,093')
  expect(integer(45093, 'pt-BR')).toBe('45.093')
})

test('a missing number is a dash and zero is a number', () => {
  expect(percent(null, 'en')).toBe('—')
  expect(percent(0, 'en')).toBe('0.0%')
})
