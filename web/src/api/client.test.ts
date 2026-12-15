import { expect, test } from 'vitest'
import { errorCode } from './client'

test('keeps the code the API sent', () => {
  expect(errorCode({ error: { code: 'game_finished', message: '', details: {} } })).toBe('game_finished')
})

test('anything else means the API did not answer', () => {
  for (const body of [undefined, null, '', '<html>', {}, { error: 'x' }]) {
    expect(errorCode(body)).toBe('backend_unavailable')
  }
})
