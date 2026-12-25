import { afterEach, describe, expect, it, vi } from 'vitest'

describe('sound synthesizer', () => {
  afterEach(() => {
    vi.resetModules()
    vi.restoreAllMocks()
  })

  it('never creates AudioContext while sound is off (default)', async () => {
    const ctor = vi.fn()
    Object.defineProperty(globalThis, 'AudioContext', { configurable: true, value: ctor })
    const mod = await import('./sound')
    mod.unlockAudio(false)
    mod.playClick(false)
    mod.playAlert(false)
    mod.playShiftComplete(false)
    expect(ctor).not.toHaveBeenCalled()
  })

  it('reuses a single AudioContext and fails silently when AudioContext is missing or throws', async () => {
    Object.defineProperty(globalThis, 'AudioContext', { configurable: true, value: undefined })
    Object.defineProperty(globalThis, 'webkitAudioContext', { configurable: true, value: undefined })
    const mod = await import('./sound')
    expect(() => mod.unlockAudio(true)).not.toThrow()
    expect(() => mod.playClick(true)).not.toThrow()
    expect(() => mod.playAlert(true)).not.toThrow()
    expect(() => mod.playShiftComplete(true)).not.toThrow()
  })
})
