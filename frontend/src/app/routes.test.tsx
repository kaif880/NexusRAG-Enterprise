import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import type { RouteObject } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../features/auth/auth'
import type { AuthContextValue } from '../features/auth/auth'
import { HealthProvider } from '../features/health/HealthProvider'
import { PreferencesProvider } from '../features/preferences/PreferencesProvider'
import { preferencesKey } from '../features/preferences/preferences'
import type { RequestOptions } from '../lib/api'
import { ApiRequestError } from '../lib/api'
import { modules } from './modules'
import { appRoutes, RouteError } from './routes'

const health = { status: 'ok', service: 'nexusrag-api', version: '0.1.0' }
const admin: AuthContextValue = {
  state: { kind: 'authenticated', user: {
    id: 'test-admin', display_name: 'Route Test Admin', email: 'routes@example.com', is_active: true,
    department_id: null, department_name: null, roles: ['admin'],
    permissions: ['workspace:access', 'it:workspace', 'administration:preview', 'audit:read', 'monitoring:read',
      'users:manage', 'roles:assign', 'departments:manage', 'documents:read', 'documents:manage', 'documents:permissions',
      'incidents:read', 'incidents:write', 'approvals:request', 'approvals:decide'],
  } },
  retry: vi.fn(), signIn: vi.fn(), signOut: vi.fn(), refreshProfile: vi.fn(),
  request: async <T,>(path: string) => {
    if (path === '/roles') return [] as T
    if (path === '/monitoring/metrics') return { retention_seconds: 3600, sample_limit: 4096, operations: [], models: [], traces: [] } as T
    if (path === '/documents/limits') return { max_file_bytes: 1024, max_files: 3, formats: ['txt'] } as T
    return { items: [], total: 0, offset: 0, limit: 20 } as T
  },
}
const dialogs = {
  showModal(this: HTMLDialogElement) { this.setAttribute('open', '') },
  close(this: HTMLDialogElement) { this.removeAttribute('open') },
}

function renderApp(pathname = '/', routes = appRoutes, auth = admin) {
  const router = createMemoryRouter(routes, { initialEntries: [pathname] })
  const view = render(<PreferencesProvider><HealthProvider>
    <AuthContext.Provider value={auth}><RouterProvider router={router} /></AuthContext.Provider>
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
  it('labels evaluation evidence and unavailable measurements without a preview promise', async () => {
    renderApp('/evaluation')
    expect(await screen.findByText(/deterministic RAG fixture passed 7 of 7/)).toBeTruthy()
    expect(screen.getByText(/Human review and reranker measurements remain unavailable/)).toBeTruthy()
    expect(screen.queryByText('Planned capabilities')).toBeNull()
  })

  it('shows recorded monitoring metrics and identifies unavailable measurements', async () => {
    renderApp('/observability', appRoutes, { ...admin, request: async <T,>(path: string) => {
      if (path !== '/monitoring/metrics') return admin.request<T>(path)
      return {
        retention_seconds: 3600, sample_limit: 4096,
        operations: [{ operation: 'agent', count: 2, failed: 1, success_rate: .5,
          timeouts: 1, resource_limits: 0, p50_ms: 8, p95_ms: 32 }],
        models: [], traces: [{ request_id: 'synthetic-request', operation: 'mcp',
          tool: 'incident_details', model: null, outcome: 'succeeded', duration_ms: 8 }],
      } as T
    } })
    expect(await screen.findByText('50.0%')).toBeTruthy()
    expect(screen.getByText('32 ms')).toBeTruthy()
    expect(screen.getByText('synthetic-request')).toBeTruthy()
    expect(screen.getByText(/Token counts are unavailable/)).toBeTruthy()
  })

  it.each(modules)('renders $title with an active navigation link', async ({ id, path, title }) => {
    renderApp(path)
    const main = screen.getByRole('main')
    expect(await within(main).findByRole('heading', { level: 1, name: id === 'overview' ? 'Workspace overview' : title })).toBeTruthy()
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

describe('incident tickets', () => {
  it('retries a failed approval queue read', async () => {
    let reads = 0
    renderApp('/approvals', appRoutes, { ...admin, request: async <T,>(path: string) => {
      if (path.startsWith('/approvals?') && ++reads === 1) {
        throw new ApiRequestError(503, 'unavailable', 'Approvals temporarily unavailable.')
      }
      return admin.request<T>(path)
    } })
    expect(await screen.findByText('Approvals temporarily unavailable.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('No proposals in this view.')).toBeTruthy()
    expect(reads).toBe(2)
  })

  it('requires an explicit execution click after the approval decision', async () => {
    const id = '00000000-0000-4000-8000-000000000081'
    let state = 'pending'
    const calls = vi.fn()
    const view = () => ({
      id, ticket_id: 'INC-000001', incident_id: id, recommendation: 'refresh_client_session', risk: 'low',
      state, outcome: state === 'executed' ? 'plan_recorded' : null, expires_at: '2027-01-01T00:00:00Z',
      incident_version: 1, step: 'Review the affected session.', prerequisites: [], verification: [],
      evidence: [], evidence_current: true,
      available_actions: state === 'pending' ? ['approve', 'reject'] : state === 'approved' ? ['execute'] : [],
    })
    const request = async <T,>(path: string) => {
      if (path.endsWith('/approve')) { calls('approve'); state = 'approved' }
      if (path.endsWith('/execute')) { calls('execute'); state = 'executed' }
      if (path.startsWith('/approvals?')) return { items: [view()], offset: 0, limit: 20, total: 1 } as T
      if (path.startsWith('/approvals/')) return view() as T
      return admin.request<T>(path)
    }
    renderApp('/approvals?proposal=' + id, appRoutes, { ...admin, request })
    fireEvent.click(await screen.findByRole('button', { name: 'Approve plan' }))
    const record = await screen.findByRole('button', { name: 'Record approved plan' }, { timeout: 5000 })
    expect(calls.mock.calls).toEqual([['approve']])
    fireEvent.click(record)
    expect(await screen.findByText('The approved plan was recorded in ticket history.', {}, { timeout: 5000 })).toBeTruthy()
    expect(calls.mock.calls).toEqual([['approve'], ['execute']])
  })

  it('searches, opens a ticket and updates status with the current version', async () => {
    const ticket = {
      id: '00000000-0000-4000-8000-000000000071', ticket_id: 'INC-000001', kind: 'incident', title: 'Office network', status: 'open',
      severity: 'medium', priority: 'p3', department_name: 'Engineering', assignee_name: null,
      description: '<script>synthetic report</script>', updated_at: '2026-12-03T00:00:00Z', version: 2,
      allowed_statuses: ['in_progress'],
    }
    const calls = vi.fn()
    const page = (items: unknown[]) => ({ items, total: items.length, limit: 20, offset: 0 })
    const request = async <T,>(path: string, options?: RequestOptions) => {
      calls(path, options?.json)
      if (path.endsWith('/status')) {
        ticket.status = 'in_progress'
        ticket.version++
        ticket.allowed_statuses = ['resolved']
        return ticket as T
      }
      if (path.includes('/assignees')) return [] as T
      if (path.includes('/history')) return page([]) as T
      if (path.endsWith('/' + ticket.id)) return ticket as T
      if (path.startsWith('/incidents?')) return page([ticket]) as T
      return admin.request<T>(path)
    }
    renderApp('/incidents', appRoutes, { ...admin, request })
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search tickets' }), { target: { value: 'Office network' } })
    fireEvent.click(screen.getByRole('button', { name: /^Search$/ }))
    await waitFor(() => expect(calls).toHaveBeenCalledWith(expect.stringContaining('q=Office+network'), undefined))
    fireEvent.click(await screen.findByRole('button', { name: 'INC-000001' }))
    const description = await screen.findByText(ticket.description)
    expect(description.querySelector('script')).toBeNull()
    fireEvent.change(screen.getByRole('combobox', { name: 'Next status' }), { target: { value: 'in_progress' } })
    fireEvent.click(screen.getByRole('button', { name: 'Update status' }))
    await waitFor(() => expect(calls).toHaveBeenCalledWith(`/incidents/${ticket.id}/status`, {
      version: 2, status: 'in_progress', resolution: null,
    }))
    expect(await screen.findByText('INC-000001 updated.')).toBeTruthy()
  })

  it('blocks the Incidents route before querying tickets without read permission', () => {
    if (admin.state.kind !== 'authenticated') throw new Error('Expected test user')
    const calls = vi.fn()
    const request = <T,>(path: string, options?: RequestOptions) => {
      calls(path, options)
      return admin.request<T>(path, options)
    }
    renderApp('/incidents', appRoutes, { ...admin, request,
      state: { kind: 'authenticated', user: { ...admin.state.user, permissions: ['workspace:access'] } } })
    expect(screen.getByRole('heading', { name: 'Access denied' })).toBeTruthy()
    expect(calls).not.toHaveBeenCalledWith(expect.stringContaining('/incidents'), expect.anything())
  })

  it('runs a read-only investigation and separates hypotheses from linked evidence', async () => {
    const id = '00000000-0000-4000-8000-000000000072'
    const related = '00000000-0000-4000-8000-000000000073'
    const ticket = {
      id, ticket_id: 'INC-000001', kind: 'incident', title: 'Gateway connectivity', status: 'open',
      severity: 'medium', priority: 'p3', department_name: 'Engineering', assignee_name: null,
      description: 'Connection dropped.', updated_at: '2026-12-03T00:00:00Z', version: 1,
      allowed_statuses: ['in_progress'],
    }
    const calls = vi.fn()
    const request = async <T,>(path: string, options?: RequestOptions) => {
      if (path === '/agents/run') {
        calls(options?.json)
        return { result: { action: 'investigate', data: {
          status: 'hypotheses_available', incident: ticket, related_incidents: [],
          evidence: [{ id: 1, source: { kind: 'resolution', incident_id: related, ticket_id: 'INC-000002',
            title: 'Previous gateway issue', excerpt: '<script>Recorded link fault</script>' } },
          { id: 2, source: { kind: 'document', document_id: 'document', version_id: 'version',
            chunk_id: 'chunk', title: 'Gateway runbook', excerpt: 'Resolution action: restore_approved_configuration',
            start_offset: 0, end_offset: 49, source: { locations: [{ line: 1 }] } } }],
          hypotheses: [{ category: 'connectivity', evidence_id: 1, quote: 'Recorded link fault',
            diagnostic_step: 'Review existing network-health records.' }],
          recommendations: calls.mock.calls.length === 1 ? [{
            action: 'restore_approved_configuration', priority: 1, risk: 'moderate',
            step: 'Restore the approved baseline.', prerequisites: ['Confirm drift.'],
            verification: ['Confirm the symptom cleared.'], rollback: 'Restore the captured baseline.',
            evidence_id: 2, quote: 'Resolution action: restore_approved_configuration',
          }] : [],
        } } } as T
      }
      if (path.endsWith('/' + id)) return ticket as T
      if (path.includes('/assignees')) return [] as T
      return admin.request<T>(path, options)
    }
    renderApp('/incidents?ticket=' + id, appRoutes, { ...admin, request })
    fireEvent.click(await screen.findByRole('button', { name: 'Investigate incident' }))
    expect(await screen.findByRole('heading', { name: 'Verified ticket summary' })).toBeTruthy()
    expect(screen.getByText('These hypotheses require human verification.')).toBeTruthy()
    expect(screen.getByText('<script>Recorded link fault</script>').querySelector('script')).toBeNull()
    expect(screen.getByRole('link', { name: 'INC-000002 · Previous gateway issue' }).getAttribute('href'))
      .toBe('/incidents?ticket=' + related)
    expect(calls).toHaveBeenCalledWith({ action: 'investigate', incident_id: id })
    expect(screen.getByRole('heading', { name: 'Proposed resolution actions' })).toBeTruthy()
    expect(screen.getByText('Priority 1 · Moderate risk')).toBeTruthy()
    expect(screen.getByText('Confirm drift.')).toBeTruthy()
    expect(screen.getByText('Confirm the symptom cleared.')).toBeTruthy()
    expect(screen.getByText(/Restore the captured baseline/)).toBeTruthy()
    const evidenceLink = screen.getByRole('link', { name: 'Supporting evidence 2' })
    expect(document.getElementById(evidenceLink.getAttribute('href')!.slice(1))).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Investigate incident' }))
    expect(await screen.findByText('The available evidence does not support a resolution recommendation.')).toBeTruthy()
  })
})

describe('security audit', () => {
  it('queries the authorized audit API for AI governance events', async () => {
    const paths = vi.fn()
    const request = async <T,>(path: string) => {
      paths(path)
      if (path.includes('category=ai')) {
        return { items: [{ id: 'ai-event', action: 'ai_rate_limited', outcome: 'denied', actor_id: null,
          target_id: null, request_id: 'test-request', created_at: '2026-12-03T06:30:00Z' }],
        offset: 0, limit: 20, total: 1 } as T
      }
      return admin.request<T>(path)
    }
    renderApp('/security', appRoutes, { ...admin, request })
    fireEvent.change(screen.getByRole('combobox', { name: 'Event category' }), { target: { value: 'ai' } })
    expect(await screen.findByText('ai rate limited', {}, { timeout: 5000 })).toBeTruthy()
    expect(paths).toHaveBeenCalledWith('/audit-logs?limit=20&offset=0&category=ai')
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
  it('makes one title-filter request for a rapid typing burst', async () => {
    const documents = vi.fn()
    renderApp('/search', appRoutes, { ...admin, request: async <T,>(path: string) => {
      if (path.startsWith('/documents?')) documents(path)
      return admin.request<T>(path)
    } })
    const filter = await screen.findByRole('searchbox', { name: 'Find document by title' })
    await waitFor(() => expect(documents).toHaveBeenCalledTimes(1))
    for (const value of ['g', 'ga', 'gat', 'gateway']) {
      fireEvent.change(filter, { target: { value } })
    }
    expect(documents).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(documents).toHaveBeenCalledTimes(2))
    expect(documents).toHaveBeenLastCalledWith('/documents?limit=100&q=gateway')
  })

  it('uses keyword search when model assets are unavailable', async () => {
    const called = vi.fn()
    renderApp('/search', appRoutes, { ...admin, request: async <T,>(path: string) => {
      called(path)
      if (path === '/semantic/readiness') return { state: 'model_unavailable', max_top_k: 20 } as T
      if (path === '/keyword/search') return { results: [], latency_ms: 2 } as T
      return admin.request<T>(path)
    } })
    expect(await screen.findByText('The local embedding model is unavailable. Keyword search is available.')).toBeTruthy()
    expect(screen.getByRole<HTMLSelectElement>('combobox', { name: 'Search mode' }).value).toBe('keyword')
    fireEvent.change(screen.getByRole('textbox', { name: 'Search query' }), { target: { value: 'recovery' } })
    fireEvent.submit(screen.getByRole('form', { name: 'Document search' }))
    expect(await screen.findByText('No matching passages found')).toBeTruthy()
    expect(called).toHaveBeenCalledWith('/keyword/search')
  })

  it('shows hybrid source locations and links to the returned version', async () => {
    const called = vi.fn()
    const request = async <T,>(path: string, options?: RequestOptions) => {
      called(path, options)
      if (path === '/semantic/readiness') return { state: 'available', max_top_k: 20 } as T
      if (path === '/hybrid/search') return { latency_ms: 12, results: [{
        document_id: 'document-1', version_id: 'version-2', version_number: 2,
        chunk_position: 0, title: 'Recovery guide', collection: 'Help desk', excerpt: 'Reset password using the recovery portal.',
        keyword_rank: 1, semantic_rank: 1, rrf_score: 2 / 61, source: { locations: [{ line: 2 }], start: 0, end: 40 },
      }] } as T
      return admin.request<T>(path)
    }
    renderApp('/search', appRoutes, { ...admin, request })
    const search = await screen.findByRole<HTMLTextAreaElement>('textbox', { name: 'Search query' })
    const mode = screen.getByRole<HTMLSelectElement>('combobox', { name: 'Search mode' })
    await waitFor(() => expect(mode.value).toBe('semantic'))
    fireEvent.change(mode, { target: { value: 'hybrid' } })
    fireEvent.change(search, { target: { value: 'Reset password' } })
    fireEvent.submit(screen.getByRole('form', { name: 'Document search' }))
    expect(await screen.findByRole('heading', { name: 'Ranked passages' })).toBeTruthy()
    expect(screen.getByText('line 2')).toBeTruthy()
    expect(screen.getByText('Reset password').tagName).toBe('MARK')
    expect(screen.getByRole('link', { name: 'Open source preview' }).getAttribute('href'))
      .toBe('/knowledge-base?document=document-1&version=version-2')
    expect(called).toHaveBeenCalledWith('/hybrid/search', expect.objectContaining({ method: 'POST' }))
  })

  it('submits an example and renders answers safely with exact source links', async () => {
    const requested = vi.fn()
    const request = async <T,>(path: string, options?: RequestOptions) => {
      if (path !== '/answers') return admin.request<T>(path)
      requested(options)
      return { status: 'answered', answer: '<script>unsafe()</script>', citations: [{
        document_id: 'doc', version_id: 'version', chunk_id: 'chunk', title: 'Policy',
        start_offset: 2, end_offset: 9, source: { locations: [{ page: 1 }] },
      }], timing: { retrieval_ms: 10, model_ms: 30, total_ms: 41 } } as T
    }
    renderApp('/assistant', appRoutes, { ...admin, request })
    await screen.findByText('API connected')
    const example = 'Where can I find the incident escalation policy?'
    fireEvent.click(screen.getByRole('button', { name: example }))
    const draft = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Message draft' })
    expect(draft.value).toBe(example)
    expect(document.activeElement).toBe(draft)
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    const answer = await screen.findByText('<script>unsafe()</script>')
    expect(answer.querySelector('script')).toBeNull()
    expect(requested).toHaveBeenCalledWith(expect.objectContaining({ method: 'POST', json: { question: example } }))
    const citation = within(answer.parentElement!).getByRole('link', { name: 'Policy' })
    expect(citation.getAttribute('href')).toBe('/knowledge-base?document=doc&version=version&chunk=chunk&start=2&end=9')
    expect(citation.getAttribute('target')).toBe('_blank')
    expect(JSON.stringify(localStorage)).not.toContain(example)
  })

  it('blocks duplicate sends and allows cancellation, timeout, and retry', async () => {
    const requests: RequestOptions[] = []
    const request = async <T,>(path: string, options?: RequestOptions) => {
      if (path !== '/answers') return admin.request<T>(path)
      requests.push(options!)
      if (requests.length === 1) return new Promise<T>(() => {})
      if (requests.length === 2) throw new ApiRequestError(504, 'answer_provider_timeout', 'Model timed out')
      return { status: 'insufficient_evidence', answer: 'No accessible evidence.', citations: [],
        timing: { retrieval_ms: 10, model_ms: null, total_ms: 15 } } as T
    }
    renderApp('/assistant', appRoutes, { ...admin, request })
    const draft = screen.getByRole('textbox', { name: 'Message draft' })
    fireEvent.change(draft, { target: { value: 'How do I recover my account?' } })
    const form = draft.closest('form')!
    fireEvent.submit(form)
    fireEvent.submit(form)
    expect(requests).toHaveLength(1)
    expect(screen.getByText('Generating an answer…')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(requests[0].signal?.aborted).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Answer generation timed out.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('No accessible evidence.')).toBeTruthy()
    expect(requests.map(({ json }) => json)).toEqual(Array(3).fill({ question: 'How do I recover my account?' }))
  })

  it('enables document filters and requires a collection before uploading', async () => {
    renderApp('/knowledge-base')
    await screen.findByText('API connected')
    expect(screen.getByRole<HTMLInputElement>('searchbox', { name: 'Search documents' }).disabled).toBe(false)
    expect(screen.getByRole<HTMLSelectElement>('combobox', { name: 'Processing' }).disabled).toBe(false)
    expect((await screen.findByRole<HTMLButtonElement>('button', { name: 'Browse files' })).disabled).toBe(true)
    expect(screen.getByText('Create a collection to start uploading.')).toBeTruthy()
  })

  it('renders the server-reported workflow events and exact source link', async () => {
    const result = { request_id: 'request-example', steps: 2, latency_ms: 810,
      events: [{ source: 'mcp', tool: 'knowledge_search', outcome: 'succeeded', duration_ms: 700 }],
      result: { action: 'retrieve', data: { results: [{
        document_id: 'doc', version_id: 'version', chunk_id: 'chunk', title: 'Workflow source',
        start_offset: 3, end_offset: 18, excerpt: 'Synthetic source', source: { locations: [{ line: 4 }] },
      }] } } }
    const called = vi.fn()
    const request = async <T,>(path: string, options?: RequestOptions) => {
      if (path !== '/agents/run') return admin.request<T>(path)
      called(options)
      return result as T
    }
    renderApp('/workflows', appRoutes, { ...admin, request })
    fireEvent.change(screen.getByRole('textbox', { name: 'Query' }), { target: { value: 'Find reset instructions' } })
    fireEvent.click(screen.getByRole('button', { name: 'Run agent' }))
    expect(await screen.findByText('MCP · knowledge_search · succeeded · 0.70 s')).toBeTruthy()
    expect(screen.queryByText(/Graph ·/)).toBeNull()
    expect(screen.getByText('Completed · 2 steps · 0.81 s')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Workflow source' }).getAttribute('href'))
      .toBe('/knowledge-base?document=doc&version=version&chunk=chunk&start=3&end=18')
    expect(called).toHaveBeenCalledWith(expect.objectContaining({ json: { action: 'retrieve', query: 'Find reset instructions' } }))
  })

  it('cancels a workflow and retries the same input after a timeout', async () => {
    const requests: RequestOptions[] = []
    const request = async <T,>(path: string, options?: RequestOptions) => {
      if (path !== '/agents/run') return admin.request<T>(path)
      requests.push(options!)
      if (requests.length === 1) return new Promise<T>(() => {})
      if (requests.length === 2) throw new ApiRequestError(504, 'agent_timeout', 'Deadline reached.')
      return { request_id: 'request-example', steps: 2, latency_ms: 55, events: [],
        result: { action: 'answer', data: { status: 'insufficient_evidence', answer: 'No verified evidence.', citations: [] } } } as T
    }
    renderApp('/workflows', appRoutes, { ...admin, request })
    fireEvent.change(screen.getByRole('combobox', { name: 'Action' }), { target: { value: 'answer' } })
    const query = screen.getByRole('textbox', { name: 'Query' })
    fireEvent.change(query, { target: { value: 'Find reset instructions' } })
    fireEvent.click(screen.getByRole('button', { name: 'Run agent' }))
    fireEvent.submit(query.closest('form')!)
    expect(requests).toHaveLength(1)
    expect(screen.queryByRole('heading', { name: 'Execution events' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(requests[0].signal?.aborted).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('The workflow timed out.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('No verified evidence.')).toBeTruthy()
    expect(requests.map(({ json }) => json)).toEqual(Array(3).fill({ action: 'answer', query: 'Find reset instructions' }))
  })

  it('renders a grounded workflow answer as text and opens its cited span after an error and retry', async () => {
    let attempts = 0
    const answer = '<script>quoted evidence</script>'
    const request = async <T,>(path: string) => {
      if (path !== '/agents/run') return admin.request<T>(path)
      if (++attempts === 1) throw new ApiRequestError(503, 'answer_provider_disabled', 'Local answer generation is disabled.')
      return { request_id: 'request-example', steps: 2, latency_ms: 1000, events: [],
        result: { action: 'answer', data: { status: 'answered', answer, citations: [{
          document_id: 'doc', version_id: 'version', chunk_id: 'chunk', title: 'Grounded source',
          start_offset: 2, end_offset: 34, source: { locations: [{ line: 6 }] },
        }] } } } as T
    }
    renderApp('/workflows', appRoutes, { ...admin, request })
    fireEvent.change(screen.getByRole('combobox', { name: 'Action' }), { target: { value: 'answer' } })
    fireEvent.change(screen.getByRole('textbox', { name: 'Query' }), { target: { value: 'Find reset instructions' } })
    fireEvent.click(screen.getByRole('button', { name: 'Run agent' }))
    expect(await screen.findByText('Local answer generation is disabled.')).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Execution events' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('heading', { name: 'Grounded answer' })).toBeTruthy()
    const quote = screen.getByText(answer)
    expect(quote.querySelector('script')).toBeNull()
    expect(screen.getByRole('link', { name: 'Grounded source' }).getAttribute('href'))
      .toBe('/knowledge-base?document=doc&version=version&chunk=chunk&start=2&end=34')
    expect(screen.getByText('line 6')).toBeTruthy()
  })
})
