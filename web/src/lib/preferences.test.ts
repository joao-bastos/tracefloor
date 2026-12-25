import { afterEach, describe, expect, it } from 'vitest'
import { DEFAULT_PREFERENCES, loadPreferences, PREF_KEYS } from './preferences'

function mockStorage(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial))
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key: string) => data.get(key) ?? null,
      setItem: (key: string, val: string) => void data.set(key, val),
      removeItem: (key: string) => void data.delete(key),
      clear: () => void data.clear(),
    },
  })
}

describe('preferences', () => {
  afterEach(() => {
    mockStorage()
  })

  it('defaults to diorama, light, sound off, system motion', () => {
    mockStorage()
    expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES)
  })

  it('reads persisted values and falls back safely on corrupted entries', () => {
    mockStorage({
      [PREF_KEYS.view]: 'plain',
      [PREF_KEYS.theme]: 'dark',
      [PREF_KEYS.sound]: 'loud-invalid',
      [PREF_KEYS.motion]: 'reduced',
    })
    expect(loadPreferences()).toEqual({
      view: 'plain',
      theme: 'dark',
      sound: 'off',
      motion: 'reduced',
    })
  })
})
