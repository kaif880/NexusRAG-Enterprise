import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ChevronRight, Menu, Moon, Search, Sun } from 'lucide-react'
import { Outlet, useLocation, useMatches } from 'react-router'
import { IconButton } from '../../components/ui'
import { BackendIndicator } from '../../features/health/BackendStatus'
import { HealthProvider } from '../../features/health/HealthProvider'
import { usePreferences } from '../../features/preferences/preferences'
import type { AppModule } from '../modules'
import { PageSearch } from './PageSearch'
import { DesktopSidebar, MobileDrawer } from './Sidebar'

const desktopMedia = '(min-width: 62rem)'

function ShellContent() {
  const [searchOpen, setSearchOpen] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const { preferences, setPreference } = usePreferences()
  const { pathname } = useLocation()
  const previousPath = useRef(pathname)
  const contentRef = useRef<HTMLElement>(null)
  const route = useMatches().at(-1)?.handle as AppModule | undefined
  const title = route?.title ?? 'Page unavailable'
  const themeLabel = preferences.theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'

  useLayoutEffect(() => {
    document.title = `${title} · NexusRAG Enterprise`
    if (previousPath.current !== pathname) {
      previousPath.current = pathname
      document.documentElement.scrollTop = 0
      contentRef.current?.focus({ preventScroll: true })
    }
  }, [pathname, title])

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && !event.isComposing) {
        event.preventDefault()
        if (!event.repeat) {
          setDrawerOpen(false)
          setSearchOpen(true)
        }
      }
    }

    const media = window.matchMedia?.(desktopMedia)
    function closeDrawerOnDesktop(event: MediaQueryListEvent) {
      if (event.matches) setDrawerOpen(false)
    }

    window.addEventListener('keydown', shortcut)
    media?.addEventListener('change', closeDrawerOnDesktop)
    return () => {
      window.removeEventListener('keydown', shortcut)
      media?.removeEventListener('change', closeDrawerOnDesktop)
    }
  }, [])

  return (
    <div className="app-shell" data-collapsed={preferences.sidebarCollapsed}>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <DesktopSidebar collapsed={preferences.sidebarCollapsed}
        onToggle={() => setPreference('sidebarCollapsed', !preferences.sidebarCollapsed)} />
      <MobileDrawer open={drawerOpen} onDismiss={() => setDrawerOpen(false)} />

      <div className="app-shell__body">
        <header className="topbar">
          <div className="topbar__start">
            <div className="mobile-nav-trigger">
              <IconButton icon={Menu} label="Open navigation" aria-controls="mobile-navigation"
                aria-expanded={drawerOpen} aria-haspopup="dialog" onClick={() => setDrawerOpen(true)} />
            </div>
            <nav aria-label="Breadcrumb" className="breadcrumbs">
              <ol>
                <li className="breadcrumbs__section">{route?.section ?? 'Workspace'}<ChevronRight size={14} aria-hidden="true" /></li>
                <li aria-current="page">{title}</li>
              </ol>
            </nav>
          </div>
          <div className="topbar__actions">
            <button className="search-trigger" type="button" aria-label="Search pages"
              aria-haspopup="dialog" aria-controls="page-search" aria-keyshortcuts="Control+k Meta+k"
              onClick={() => setSearchOpen(true)}>
              <Search size={17} aria-hidden="true" /><span>Search pages</span><kbd aria-hidden="true">Ctrl K</kbd>
            </button>
            <BackendIndicator announce={route?.id !== 'overview'} />
            <IconButton label={themeLabel} icon={preferences.theme === 'dark' ? Sun : Moon}
              onClick={() => setPreference('theme', preferences.theme === 'dark' ? 'light' : 'dark')} />
          </div>
        </header>
        <main className="content" ref={contentRef} id="main-content" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
      <PageSearch open={searchOpen} onDismiss={() => setSearchOpen(false)} />
    </div>
  )
}

export function AppShell() {
  return <HealthProvider><ShellContent /></HealthProvider>
}
