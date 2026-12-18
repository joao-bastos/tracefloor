import { expect, test } from 'vitest'
import { amount, integer, percent } from './format'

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

test('a material amount keeps one decimal at most', () => {
  expect(amount(5321.25, 'en')).toBe('5,321.3')
  expect(amount(5321.25, 'pt-BR')).toBe('5.321,3')
  expect(amount(2, 'en')).toBe('2')
})
