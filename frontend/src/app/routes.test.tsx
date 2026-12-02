import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import type { RouteObject } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../features/auth/auth'
import type { AuthContextValue } from '../features/auth/auth'
import { HealthProvider } from '../features/health/HealthProvider'
import { PreferencesProvider } from '../features/preferences/PreferencesProvider'
import { preferencesKey } from '../features/preferences/preferences'
import { modules } from './modules'
import { appRoutes, RouteError } from './routes'

const health = { status: 'ok', service: 'nexusrag-api', version: '0.1.0' }
const admin: AuthContextValue = {
  state: { kind: 'authenticated', user: {
    id: 'test-admin', display_name: 'Route Test Admin', email: 'routes@example.com', is_active: true,
    department_id: null, department_name: null, roles: ['admin'],
    permissions: ['workspace:access', 'it:workspace', 'administration:preview', 'audit:read',
      'users:manage', 'roles:assign', 'departments:manage', 'documents:read', 'documents:manage', 'documents:permissions'],
  } },
  retry: vi.fn(), signIn: vi.fn(), signOut: vi.fn(), refreshProfile: vi.fn(),
  request: async <T,>(path: string) => {
    if (path === '/roles') return [] as T
    if (path === '/documents/limits') return { max_file_bytes: 1024, max_files: 3, formats: ['txt'] } as T
    return { items: [], total: 0, offset: 0, limit: 20 } as T
  },
}
const dialogs = {
  showModal(this: HTMLDialogElement) { this.setAttribute('open', '') },
  close(this: HTMLDialogElement) { this.removeAttribute('open') },
}

function renderApp(pathname = '/', routes = appRoutes) {
  const router = createMemoryRouter(routes, { initialEntries: [pathname] })
  const view = render(<PreferencesProvider><HealthProvider>
    <AuthContext.Provider value={admin}><RouterProvider router={router} /></AuthContext.Provider>
  </HealthProvider></PreferencesProvider>)
  return { ...view, router }
}

beforeEach(() => {
  localStorage.clear()
  vi.stubGlobal('fetch', vi.fn(async () => Response.json(health)))
  for (const [key, method] of Object.entries(dialogs)) {
    Object.defineProperty(HTMLDialogElement.prototype, key, { configurable: true, value: method })
  }
})

afterEach(() => {
  cleanup()
  for (const key of Object.keys(dialogs)) Reflect.deleteProperty(HTMLDialogElement.prototype, key)
})

describe('route composition', () => {
  it.each(modules)('renders $title with an active navigation link', async ({ id, path, title }) => {
    renderApp(path)
    const main = screen.getByRole('main')
    expect(within(main).getByRole('heading', { level: 1, name: id === 'overview' ? 'Workspace overview' : title })).toBeTruthy()
    const nav = within(screen.getByRole('navigation', { name: 'Main navigation' }))
    expect(nav.getByRole('link', { name: title }).getAttribute('aria-current')).toBe('page')
    expect(await screen.findByText('API connected')).toBeTruthy()
  })

  it('keeps the shell and liveness result across navigation', async () => {
    renderApp('/')
    await screen.findByText('nexusrag-api · v0.1.0')
    fireEvent.click(screen.getByRole('link', { name: /Knowledge Base Organize/ }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Knowledge Base' })).toBeTruthy()
    expect(screen.getByRole('main')).toBe(document.activeElement)
    expect(within(screen.getByRole('navigation', { name: 'Breadcrumb' })).getByText('Knowledge Base')).toBeTruthy()
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('offers a route back from an unknown URL', async () => {
    renderApp('/does-not-exist')
    expect(screen.getByRole('heading', { name: 'Page not found' })).toBeTruthy()
    fireEvent.click(screen.getByRole('link', { name: 'Back to Overview' }))
    expect(await screen.findByRole('heading', { name: 'Workspace overview' })).toBeTruthy()
  })

  it('keeps navigation available after a route error and hides error details', async () => {
    const [root] = appRoutes
    const routes: RouteObject[] = [{
      ...root,
      index: false,
      children: [
        ...(root.children ?? []),
        {
          path: '/broken',
          loader() { throw new Error('Private route error details') },
          errorElement: <RouteError />,
        },
      ],
    }]
    const { router } = renderApp('/', routes)
    await screen.findByText('API connected')
    await act(async () => { await router.navigate('/broken') })
    expect(screen.getByRole('heading', { name: 'Page temporarily unavailable' })).toBeTruthy()
    expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeTruthy()
    expect(screen.queryByText('Private route error details')).toBeNull()
  })
})

describe('navigation interactions', () => {
  it('filters pages and opens a keyboard-selected result from Ctrl+K', async () => {
    renderApp()
    await screen.findByText('API connected')
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true })
    const dialog = within(screen.getByRole('dialog', { name: 'Search pages' }))
    const input = dialog.getByRole('combobox')
    expect(document.activeElement).toBe(input)
    fireEvent.change(input, { target: { value: 'administration' } })
    expect(dialog.getAllByRole('option')).toHaveLength(7)
    fireEvent.keyDown(input, { key: 'ArrowDown' })
    expect(dialog.getByRole('option', { name: /Observability/, selected: true })).toBeTruthy()
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(await screen.findByRole('heading', { name: 'Observability', level: 1 })).toBeTruthy()
    expect(screen.queryByRole('dialog', { name: 'Search pages' })).toBeNull()
  })

  it('closes mobile navigation after selecting a route', async () => {
    renderApp()
    await screen.findByText('API connected')
    const toggle = screen.getByRole('button', { name: 'Open navigation' })
    fireEvent.click(toggle)
    const drawer = within(screen.getByRole('dialog', { name: 'Navigation' }))
    expect(toggle.getAttribute('aria-expanded')).toBe('true')
    fireEvent.click(drawer.getByRole('link', { name: 'AI Assistant' }))
    expect(await screen.findByRole('heading', { name: 'AI Assistant', level: 1 })).toBeTruthy()
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByRole('dialog', { name: 'Navigation' })).toBeNull()
  })
})

describe('local preferences', () => {
  it('restores theme, sidebar, and motion preferences after remounting', async () => {
    const first = renderApp('/settings')
    await screen.findByText('API connected')
    fireEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }))
    fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Reduce motion' }))
    expect(JSON.parse(localStorage.getItem(preferencesKey) ?? '{}')).toEqual({
      theme: 'dark', sidebarCollapsed: true, reduceMotion: true,
    })
    first.unmount()

    renderApp('/settings')
    await screen.findByText('API connected')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(document.documentElement.dataset.reduceMotion).toBe('true')
    expect(screen.getByRole('button', { name: 'Expand sidebar' })).toBeTruthy()
    expect(screen.getByRole<HTMLInputElement>('radio', { name: 'Dark' }).checked).toBe(true)
  })

  it('uses defaults when stored data is invalid', async () => {
    localStorage.setItem(preferencesKey, 'invalid JSON')
    renderApp('/settings')
    await screen.findByText('API connected')
    expect(screen.getByRole<HTMLInputElement>('radio', { name: 'Light' }).checked).toBe(true)
    expect(document.documentElement.dataset.reduceMotion).toBe('false')
  })
})

describe('unavailable services', () => {
  it('allows local assistant drafts while Send remains disabled', async () => {
    renderApp('/assistant')
    await screen.findByText('API connected')
    const example = 'Where can I find the incident escalation policy?'
    fireEvent.click(screen.getByRole('button', { name: example }))
    const draft = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Message draft' })
    expect(draft.value).toBe(example)
    expect(document.activeElement).toBe(draft)
    expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Send' }).disabled).toBe(true)
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('enables document filters and requires a collection before uploading', async () => {
    renderApp('/knowledge-base')
    await screen.findByText('API connected')
    expect(screen.getByRole<HTMLInputElement>('searchbox', { name: 'Search documents' }).disabled).toBe(false)
    expect(screen.getByRole<HTMLSelectElement>('combobox', { name: 'Processing' }).disabled).toBe(false)
    expect((await screen.findByRole<HTMLButtonElement>('button', { name: 'Browse files' })).disabled).toBe(true)
    expect(screen.getByText('Create a collection to start uploading.')).toBeTruthy()
  })
})
