import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { apiRequest, ApiRequestError } from '../../lib/api'
import type { RequestOptions } from '../../lib/api'
import { AuthContext, parseProfile, parseSession } from './auth'
import type { AccessSession, AuthState } from './auth'

const cookieMutation = { method: 'POST', cookie: true } as const

async function serializeCookies<T>(operation: () => Promise<T>): Promise<T> {
  // Same-origin tabs share the refresh cookie and must rotate it sequentially.
  if (navigator.locks) return await navigator.locks.request('nexusrag.auth.cookie', operation)
  return operation()
}

function unauthorized(error: unknown) {
  return error instanceof ApiRequestError && error.status === 401
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ kind: 'loading' })
  const session = useRef<AccessSession | null>(null)
  const pendingRefresh = useRef<Promise<AccessSession | null> | null>(null)
  const interactive = useRef(false)
  const generation = useRef(0)

  const updateSession = useCallback((value: AccessSession | null, expired = false) => {
    session.current = value
    setState(value ? { kind: 'authenticated', user: value.user } : { kind: 'guest', expired })
  }, [])

  const restore = useCallback((): Promise<AccessSession | null> => {
    if (interactive.current) return Promise.resolve(null)
    if (pendingRefresh.current) return pendingRefresh.current

    const expected = generation.current
    const wasAuthenticated = session.current !== null
    const task = serializeCookies(() => apiRequest<unknown>('/auth/refresh', cookieMutation))
      .then((value) => {
        const restored = parseSession(value)
        if (generation.current !== expected) return null
        updateSession(restored)
        return restored
      })
      .catch((error: unknown) => {
        if (generation.current !== expected) return null
        if (unauthorized(error)) updateSession(null, wasAuthenticated)
        else if (!wasAuthenticated) setState({ kind: 'unavailable' })
        return null
      })
      .finally(() => { pendingRefresh.current = null })
    pendingRefresh.current = task
    return task
  }, [updateSession])

  useEffect(() => { void restore() }, [restore])

  async function signIn(email: string, password: string) {
    if (interactive.current) return
    interactive.current = true
    generation.current += 1
    try {
      if (pendingRefresh.current) await pendingRefresh.current
      const value = await serializeCookies(() => apiRequest<unknown>('/auth/login', {
        ...cookieMutation, json: { email, password },
      }))
      updateSession(parseSession(value))
    } finally { interactive.current = false }
  }

  async function signOut() {
    if (interactive.current) return
    interactive.current = true
    generation.current += 1
    try {
      if (pendingRefresh.current) await pendingRefresh.current
      await serializeCookies(() => apiRequest('/auth/logout', cookieMutation))
      updateSession(null)
    } finally { interactive.current = false }
  }

  const request = useCallback(async function authorizedRequest<T>(path: string, options: RequestOptions = {}) {
    const current = session.current
    if (!current || interactive.current) throw new ApiRequestError(401, 'authentication_required', 'Sign in to continue.')
    try {
      return await apiRequest<T>(path, { ...options, token: current.access_token })
    } catch (error) {
      if (!unauthorized(error) || options.signal?.aborted) throw error
      const latest = session.current
      const renewed = latest && latest !== current ? latest : await restore()
      if (!renewed || options.signal?.aborted || interactive.current) throw error
      try {
        return await apiRequest<T>(path, { ...options, token: renewed.access_token })
      } catch (retryError) {
        if (unauthorized(retryError) && session.current === renewed) updateSession(null, true)
        throw retryError
      }
    }
  }, [restore, updateSession])

  async function refreshProfile() {
    const user = parseProfile(await request<unknown>('/auth/me'))
    if (session.current?.user.id === user.id) updateSession({ ...session.current, user })
  }

  function retry() {
    setState({ kind: 'loading' })
    void restore()
  }

  return <AuthContext.Provider value={{ state, signIn, signOut, retry, request, refreshProfile }}>{children}</AuthContext.Provider>
}
