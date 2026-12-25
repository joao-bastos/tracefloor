/**
 * Subtle synthesized sound effects via native Web Audio API (AD-030, criteria 13-14).
 * Zero external dependencies, muted by default, single lazily reused AudioContext unlocked
 * synchronously inside user click handlers, fails silently if AudioContext is unavailable.
 */

type AudioContextCtor = typeof AudioContext

let sharedContext: AudioContext | null = null

function getAudioCtor(): AudioContextCtor | null {
  const w = globalThis as unknown as {
    AudioContext?: AudioContextCtor
    webkitAudioContext?: AudioContextCtor
  }
  return w.AudioContext ?? w.webkitAudioContext ?? null
}

function getOrCreateContext(): AudioContext | null {
  if (sharedContext) return sharedContext
  const Ctor = getAudioCtor()
  if (!Ctor) return null
  try {
    sharedContext = new Ctor()
    return sharedContext
  } catch {
    return null
  }
}

/** Call synchronously inside a click handler when sound is enabled to satisfy autoplay rules. */
export function unlockAudio(enabled: boolean): void {
  if (!enabled) return
  const ctx = getOrCreateContext()
  if (!ctx) return
  try {
    if (ctx.state === 'suspended') {
      void ctx.resume().catch(() => {})
    }
  } catch {
    // Ignore autoplay or audio hardware errors.
  }
}

function playTone(
  enabled: boolean,
  notes: readonly { freq: number; delay: number; duration: number; gain: number; type?: OscillatorType }[],
): void {
  if (!enabled) return
  const ctx = getOrCreateContext()
  if (!ctx) return
  try {
    if (ctx.state === 'suspended') {
      void ctx.resume().catch(() => {})
    }
    const now = ctx.currentTime
    for (const note of notes) {
      const osc = ctx.createOscillator()
      const amp = ctx.createGain()
      osc.type = note.type ?? 'triangle'
      osc.frequency.setValueAtTime(note.freq, now + note.delay)
      amp.gain.setValueAtTime(0.0001, now + note.delay)
      amp.gain.exponentialRampToValueAtTime(note.gain, now + note.delay + 0.015)
      amp.gain.exponentialRampToValueAtTime(0.0001, now + note.delay + note.duration)
      osc.connect(amp)
      amp.connect(ctx.destination)
      osc.start(now + note.delay)
      osc.stop(now + note.delay + note.duration + 0.02)
    }
  } catch {
    // Degrade silently (criterion 14).
  }
}

export function playClick(enabled: boolean): void {
  playTone(enabled, [{ freq: 520, delay: 0, duration: 0.055, gain: 0.06, type: 'triangle' }])
}

export function playAlert(enabled: boolean): void {
  playTone(enabled, [
    { freq: 440, delay: 0, duration: 0.11, gain: 0.08, type: 'sawtooth' },
    { freq: 330, delay: 0.12, duration: 0.15, gain: 0.08, type: 'sawtooth' },
  ])
}

export function playShiftComplete(enabled: boolean): void {
  playTone(enabled, [
    { freq: 523.25, delay: 0, duration: 0.12, gain: 0.07, type: 'triangle' },
    { freq: 659.25, delay: 0.09, duration: 0.14, gain: 0.07, type: 'triangle' },
    { freq: 783.99, delay: 0.18, duration: 0.2, gain: 0.08, type: 'triangle' },
  ])
}
