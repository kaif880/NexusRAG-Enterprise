import { useEffect, useState } from 'react'
import { errorMessage } from '../../lib/api'
import { useAuth } from '../auth/auth'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export function useResource<T>(path: string | null) {
  const { request } = useAuth()
  const [revision, setRevision] = useState(0)
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>()
  const key = path + '#' + revision

  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    void request<T>(path, { signal: controller.signal }).then(
      (data) => { if (!controller.signal.aborted) setResult({ key, data }) },
      (error) => {
        if (!controller.signal.aborted) setResult({ key, error: errorMessage(error, 'Unable to load this information.') })
      },
    )
    return () => controller.abort()
  }, [key, path, request])

  return {
    data: result?.key === key ? result.data : undefined,
    error: result?.key === key ? result.error : undefined,
    reload: () => setRevision((value) => value + 1),
  }
}

export function useOperation() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run(operation: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await operation() }
    catch (failure) { setError(errorMessage(failure, 'The change could not be saved. Check the connection and try again.')) }
    finally { setBusy(false) }
  }

  return { busy, error, run }
}
