const DEFAULT_BASE_URL = 'http://127.0.0.1:8000'
const REQUEST_TIMEOUT_MS = 5_000

export interface BackendHealth {
  status: 'ok'
  service: string
  version: string
}

function healthUrl(): URL {
  const baseUrl = import.meta.env.VITE_API_BASE_URL?.trim() || DEFAULT_BASE_URL
  const url = new URL(baseUrl)

  if (
    !['http:', 'https:'].includes(url.protocol) ||
    url.username || url.password || url.search || url.hash
  ) {
    throw new Error('VITE_API_BASE_URL must be an HTTP(S) URL without credentials, query or fragment.')
  }

  url.pathname = `${url.pathname.replace(/\/+$/, '')}/health`
  return url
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
    const response = await fetch(healthUrl(), {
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
