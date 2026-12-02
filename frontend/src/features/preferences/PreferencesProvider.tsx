import { useLayoutEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { PreferencesContext, preferencesKey, readPreferences } from './preferences'
import type { Preferences } from './preferences'

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [preferences, setPreferences] = useState(readPreferences)

  useLayoutEffect(() => {
    const root = document.documentElement
    root.dataset.theme = preferences.theme
    root.dataset.reduceMotion = String(preferences.reduceMotion)
    try {
      window.localStorage.setItem(preferencesKey, JSON.stringify(preferences))
    } catch {
      // Keep the preferences for this session when storage is unavailable.
    }
  }, [preferences])

  function setPreference<Key extends keyof Preferences>(key: Key, value: Preferences[Key]) {
    setPreferences((current) => ({ ...current, [key]: value }))
  }

  return <PreferencesContext.Provider value={{ preferences, setPreference }}>{children}</PreferencesContext.Provider>
}
