import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { appRoutes } from '../../app/routes'
import { HealthProvider } from '../health/HealthProvider'
import { PreferencesProvider } from '../preferences/PreferencesProvider'
import { AuthProvider } from './AuthProvider'
import type { UserProfile } from './auth'

const employee: UserProfile = {
  id: 'account-employee', display_name: 'Integration Employee', email: 'employee@example.com',
  is_active: true, department_id: null, department_name: null, roles: ['employee'],
  permissions: ['workspace:access'],
}
const admin: UserProfile = {
  ...employee, id: 'account-admin', display_name: 'Integration Admin', email: 'admin@example.com',
  roles: ['admin'], permissions: ['workspace:access', 'users:manage', 'roles:assign',
    'audit:read', 'departments:manage', 'administration:preview', 'it:workspace'],
}
const stopped = () => Response.json({ code: 'authentication_required', message: 'Authentication required.' }, { status: 401 })
const signedIn = (user: UserProfile) => Response.json({ user, access_token: 'test-memory-token', expires_in: 300 })

function renderSession(path: string, respond: (url: URL, options: RequestInit) => Response) {
  const fetch = vi.fn(async (url: URL, options: RequestInit) => {
    if (url.pathname === '/health') return Response.json({ status: 'ok', service: 'nexusrag-api', version: '0.1.0' })
    return respond(url, options)
  })
  vi.stubGlobal('fetch', fetch)
  const router = createMemoryRouter(appRoutes, { initialEntries: [path] })
  render(<PreferencesProvider><HealthProvider><AuthProvider><RouterProvider router={router} /></AuthProvider></HealthProvider></PreferencesProvider>)
  return { fetch, router }
}

afterEach(() => {
  cleanup()
  localStorage.clear()
})

describe('session and protected routes', () => {
  it('redirects a guest to sign in, opens the original route after login, and logs out', async () => {
    const { fetch, router } = renderSession('/profile', (url) => {
      if (url.pathname.endsWith('/login')) return signedIn(admin)
      if (url.pathname.endsWith('/logout')) return new Response(null, { status: 204 })
      return stopped()
    })
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(router.state.location.pathname).toBe('/login')
    fireEvent.change(screen.getByLabelText('Email address'), { target: { value: admin.email } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'temporary-qa-input' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'My profile' })).toBeTruthy()
    expect(screen.getByText(admin.email)).toBeTruthy()
    const loginCall = fetch.mock.calls.find(([url]) => url.pathname.endsWith('/login'))?.[1]
    expect(loginCall?.credentials).toBe('include')
    expect(new Headers(loginCall?.headers).get('X-CSRF-Protection')).toBe('1')
    expect(JSON.stringify(localStorage)).not.toContain('test-memory-token')

    fireEvent.click(within(screen.getByRole('banner', { name: 'Workspace toolbar' })).getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(fetch.mock.calls.some(([url]) => url.pathname.endsWith('/logout'))).toBe(true)
  })

  it('restores a real-session-shaped employee profile and denies a direct admin route', async () => {
    const { fetch } = renderSession('/users', (url) =>
      url.pathname.endsWith('/refresh') ? signedIn(employee) : stopped())
    expect(await screen.findByRole('heading', { name: 'Access denied' })).toBeTruthy()
    const nav = within(screen.getByRole('navigation', { name: 'Main navigation' }))
    expect(nav.getByRole('link', { name: 'My profile' })).toBeTruthy()
    expect(nav.queryByRole('link', { name: 'User Management' })).toBeNull()
    expect(nav.queryByRole('link', { name: 'Incidents & Tickets' })).toBeNull()
    expect(fetch.mock.calls.some(([url]) => url.pathname.endsWith('/users'))).toBe(false)
  })

  it('shows an expired-session notice when a protected call and renewal are both rejected', async () => {
    let restores = 0
    renderSession('/departments', (url) => {
      if (url.pathname.endsWith('/refresh') && ++restores === 1) return signedIn(admin)
      return stopped()
    })
    expect(await screen.findByText('Your session expired. Sign in again to continue.')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(restores).toBe(2)
  })

  it('shows the API login error and clears the password field', async () => {
    renderSession('/login', (url) => url.pathname.endsWith('/login') ?
      Response.json({ code: 'invalid_credentials', message: 'Invalid email or password.' }, { status: 401 }) : stopped())
    await waitFor(() => expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Sign in' }).disabled).toBe(false))
    fireEvent.change(screen.getByLabelText('Email address'), { target: { value: employee.email } })
    const password = screen.getByLabelText<HTMLInputElement>('Password')
    fireEvent.change(password, { target: { value: 'temporary-qa-input' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect((await screen.findByRole('alert')).textContent).toBe('Invalid email or password.')
    expect(password.value).toBe('')
  })
})
