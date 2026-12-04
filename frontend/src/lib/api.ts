const REQUEST_TIMEOUT_MS = 5_000
const WORKSPACE_REQUEST_TIMEOUT_MS = 20_000

export interface BackendHealth {
  status: 'ok'
  service: string
  version: string
}

function apiUrl(path: string): URL {
  const baseUrl = import.meta.env.VITE_API_BASE_URL?.trim() ||
    (import.meta.env.DEV ? 'http://127.0.0.1:8000' : window.location.origin)
  const url = new URL(baseUrl)

  if (
    !['http:', 'https:'].includes(url.protocol) ||
    url.username || url.password || url.search || url.hash
  ) {
    throw new Error('VITE_API_BASE_URL must be an HTTP(S) URL without credentials, query or fragment.')
  }

  const endpoint = new URL(path, url.origin)
  url.pathname = `${url.pathname.replace(/\/+$/, '')}${endpoint.pathname}`
  url.search = endpoint.search
  return url
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT'
  json?: unknown
  form?: FormData
  responseType?: 'blob'
  token?: string
  cookie?: boolean
  signal?: AbortSignal
  timeoutMs?: number
}

export class ApiRequestError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) { super(message) }
}

export function errorMessage(error: unknown, fallback: string) {
  return error instanceof ApiRequestError ? error.message : fallback
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers = new Headers({ Accept: 'application/json' })
  if (options.token) headers.set('Authorization', `Bearer ${options.token}`)
  if (options.cookie) headers.set('X-CSRF-Protection', '1')
  if (options.json !== undefined) headers.set('Content-Type', 'application/json')
  const timeout = AbortSignal.timeout(options.timeoutMs ?? (options.form ? 65_000 : options.responseType === 'blob' ? 30_000 : WORKSPACE_REQUEST_TIMEOUT_MS))
  const response = await fetch(apiUrl(`/api/v1${path}`), {
    method: options.method ?? 'GET', headers, cache: 'no-store',
    credentials: options.cookie ? 'include' : 'omit',
    body: options.form ?? (options.json === undefined ? undefined : JSON.stringify(options.json)),
    signal: options.signal ? AbortSignal.any([options.signal, timeout]) : timeout,
  })
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const error = body && typeof body === 'object' ? body as { code?: unknown; message?: unknown } : {}
    throw new ApiRequestError(response.status, typeof error.code === 'string' ? error.code : 'request_failed',
      typeof error.message === 'string' ? error.message : 'The request could not be completed.')
  }
  if (options.responseType === 'blob') return await response.blob() as T
  return (response.status === 204 ? undefined : await response.json()) as T
}

function isBackendHealth(body: unknown): body is BackendHealth {
  return (
    typeof body === 'object' && body !== null &&
    'status' in body && body.status === 'ok' &&
    'service' in body && typeof body.service === 'string' && body.service.trim().length > 0 &&
    'version' in body && typeof body.version === 'string' && body.version.trim().length > 0
  )
}

export const api = {
  async getHealth(signal: AbortSignal): Promise<BackendHealth> {
    const response = await fetch(apiUrl('/health'), {
      headers: { Accept: 'application/json' },
      cache: 'no-store',
      credentials: 'omit',
      signal: AbortSignal.any([signal, AbortSignal.timeout(REQUEST_TIMEOUT_MS)]),
    })

    if (!response.ok) {
      throw new Error(`Backend health request failed with HTTP ${response.status}.`)
    }

    const body: unknown = await response.json()
    if (!isBackendHealth(body)) {
      throw new Error('The backend returned an invalid health response.')
    }
    return body
  },
}
