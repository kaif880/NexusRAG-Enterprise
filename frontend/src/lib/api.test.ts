import { describe, expect, it, vi } from 'vitest'
import { api } from './api'

const health = { status: 'ok', service: 'nexusrag-api', version: '0.1.0' }

describe('api.getHealth', () => {
  it('requests the configured health URL and returns validated health data', async () => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.example.test/nexus/')
    const fetch = vi.fn().mockResolvedValue(Response.json(health))
    vi.stubGlobal('fetch', fetch)

    await expect(api.getHealth(new AbortController().signal)).resolves.toEqual(health)
    expect(fetch).toHaveBeenCalledWith(
      new URL('https://api.example.test/nexus/health'),
      expect.objectContaining({ cache: 'no-store', credentials: 'omit' }),
    )
  })

  it('rejects a failed HTTP response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 503 })))

    await expect(api.getHealth(new AbortController().signal)).rejects.toThrow('HTTP 503')
  })

  it('uses the browser origin for a built deployment without an override', async () => {
    vi.stubEnv('DEV', false)
    vi.stubEnv('VITE_API_BASE_URL', '')
    const fetch = vi.fn().mockResolvedValue(Response.json(health))
    vi.stubGlobal('fetch', fetch)
    try {
      await expect(api.getHealth(new AbortController().signal)).resolves.toEqual(health)
      expect(fetch).toHaveBeenCalledWith(new URL('/health', window.location.origin), expect.anything())
    } finally {
      vi.unstubAllEnvs()
    }
  })

  it('rejects an unexpected response shape', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ status: 'ok' })))

    await expect(api.getHealth(new AbortController().signal)).rejects.toThrow('invalid health response')
  })
})
