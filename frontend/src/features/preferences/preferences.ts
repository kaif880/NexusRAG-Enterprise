import { createContext, useContext } from 'react'

export const preferencesKey = 'nexusrag.preferences.v1'

export interface Preferences {
  theme: 'light' | 'dark'
  sidebarCollapsed: boolean
  reduceMotion: boolean
}

const defaults: Preferences = { theme: 'light', sidebarCollapsed: false, reduceMotion: false }

export function readPreferences(): Preferences {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(preferencesKey) ?? 'null')
    if (!value || typeof value !== 'object') return defaults

    const saved = value as Partial<Preferences>
    return {
      theme: saved.theme === 'dark' ? 'dark' : 'light',
      sidebarCollapsed: saved.sidebarCollapsed === true,
      reduceMotion: saved.reduceMotion === true,
    }
  } catch {
    return defaults
  }
}

type SetPreference = <Key extends keyof Preferences>(key: Key, value: Preferences[Key]) => void

export const PreferencesContext = createContext<{
  preferences: Preferences
  setPreference: SetPreference
} | null>(null)

export function usePreferences() {
  const value = useContext(PreferencesContext)
  if (!value) throw new Error('PreferencesProvider is required.')
  return value
}
