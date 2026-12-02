import { Moon, Sun } from 'lucide-react'
import { PageHeading } from '../../components/ui'
import { usePreferences } from './preferences'

export function SettingsPage() {
  const { preferences, setPreference } = usePreferences()

  return (
    <>
      <PageHeading title="Settings" description="Customize the interface. Your preferences are stored in this browser." />
      <div className="settings-layout">
        <section className="panel settings-panel" aria-labelledby="appearance-heading">
          <div className="panel-heading"><h2 id="appearance-heading">Appearance</h2></div>
          <fieldset className="settings-panel__body">
            <legend className="sr-only">Color theme</legend>
            <div className="theme-options">
              <label className="theme-option">
                <Sun size={19} aria-hidden="true" /><span>Light</span>
                <input type="radio" name="theme" value="light" checked={preferences.theme === 'light'}
                  onChange={() => setPreference('theme', 'light')} />
              </label>
              <label className="theme-option">
                <Moon size={19} aria-hidden="true" /><span>Dark</span>
                <input type="radio" name="theme" value="dark" checked={preferences.theme === 'dark'}
                  onChange={() => setPreference('theme', 'dark')} />
              </label>
            </div>
          </fieldset>
        </section>
        <section className="panel settings-panel" aria-labelledby="interface-heading">
          <div className="panel-heading"><h2 id="interface-heading">Navigation and accessibility</h2></div>
          <div className="settings-panel__body">
            <label className="preference-row">
              <span><strong id="compact-label">Compact sidebar</strong><small id="compact-note">Use an icon-only navigation rail on desktop.</small></span>
              <input type="checkbox" checked={preferences.sidebarCollapsed} aria-labelledby="compact-label" aria-describedby="compact-note"
                onChange={(event) => setPreference('sidebarCollapsed', event.target.checked)} />
            </label>
            <label className="preference-row">
              <span><strong id="motion-label">Reduce motion</strong><small id="motion-note">Turn off interface transitions. System motion preferences are also respected.</small></span>
              <input type="checkbox" checked={preferences.reduceMotion} aria-labelledby="motion-label" aria-describedby="motion-note"
                onChange={(event) => setPreference('reduceMotion', event.target.checked)} />
            </label>
          </div>
        </section>
      </div>
    </>
  )
}
