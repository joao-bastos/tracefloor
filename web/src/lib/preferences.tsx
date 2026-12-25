import { createContext, useCallback, useContext, useEffect, useState } from 'react'

export type ViewMode = 'diorama' | 'plain'
export type ThemeMode = 'light' | 'dark'
export type SoundMode = 'off' | 'on'
export type MotionMode = 'system' | 'reduced'

export interface UiPreferences {
  view: ViewMode
  theme: ThemeMode
  sound: SoundMode
  motion: MotionMode
}

export const PREF_KEYS = {
  view: 'tracefloor.view',
  theme: 'tracefloor.theme',
  sound: 'tracefloor.sound',
  motion: 'tracefloor.motion',
} as const

export const DEFAULT_PREFERENCES: UiPreferences = {
  view: 'diorama',
  theme: 'light',
  sound: 'off',
  motion: 'system',
}

function readOne<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  try {
    const raw = globalThis.localStorage?.getItem(key)
    if (raw && (allowed as readonly string[]).includes(raw)) {
      return raw as T
    }
  } catch {
    // Storage unavailable (private mode / restricted context): keep defaults.
  }
  return fallback
}

export function loadPreferences(): UiPreferences {
  return {
    view: readOne(PREF_KEYS.view, ['diorama', 'plain'] as const, DEFAULT_PREFERENCES.view),
    theme: readOne(PREF_KEYS.theme, ['light', 'dark'] as const, DEFAULT_PREFERENCES.theme),
    sound: readOne(PREF_KEYS.sound, ['off', 'on'] as const, DEFAULT_PREFERENCES.sound),
    motion: readOne(PREF_KEYS.motion, ['system', 'reduced'] as const, DEFAULT_PREFERENCES.motion),
  }
}

export function applyPreferencesToDocument(prefs: UiPreferences): void {
  const root = globalThis.document?.documentElement
  if (!root) return
  root.dataset.view = prefs.view
  root.dataset.theme = prefs.theme
  root.dataset.motion = prefs.motion
}

function savePreference(key: string, value: string): void {
  try {
    globalThis.localStorage?.setItem(key, value)
  } catch {
    // Ignore storage quota / privacy failures.
  }
}

interface PreferencesContextValue extends UiPreferences {
  setView: (view: ViewMode) => void
  setTheme: (theme: ThemeMode) => void
  setSound: (sound: SoundMode) => void
  setMotion: (motion: MotionMode) => void
}

const PreferencesContext = createContext<PreferencesContextValue | null>(null)

export function PreferencesProvider({ children }: { children: React.ReactNode }) {
  const [prefs, setPrefs] = useState<UiPreferences>(() => {
    const loaded = loadPreferences()
    applyPreferencesToDocument(loaded)
    return loaded
  })

  useEffect(() => {
    applyPreferencesToDocument(prefs)
  }, [prefs])

  const setView = useCallback((view: ViewMode) => {
    savePreference(PREF_KEYS.view, view)
    setPrefs((prev) => ({ ...prev, view }))
  }, [])

  const setTheme = useCallback((theme: ThemeMode) => {
    savePreference(PREF_KEYS.theme, theme)
    setPrefs((prev) => ({ ...prev, theme }))
  }, [])

  const setSound = useCallback((sound: SoundMode) => {
    savePreference(PREF_KEYS.sound, sound)
    setPrefs((prev) => ({ ...prev, sound }))
  }, [])

  const setMotion = useCallback((motion: MotionMode) => {
    savePreference(PREF_KEYS.motion, motion)
    setPrefs((prev) => ({ ...prev, motion }))
  }, [])

  return (
    <PreferencesContext.Provider value={{ ...prefs, setView, setTheme, setSound, setMotion }}>
      {children}
    </PreferencesContext.Provider>
  )
}

export function usePreferences(): PreferencesContextValue {
  const ctx = useContext(PreferencesContext)
  if (!ctx) {
    throw new Error('usePreferences must be used inside PreferencesProvider')
  }
  return ctx
}
