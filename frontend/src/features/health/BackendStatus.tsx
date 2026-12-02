import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import type { BackendHealth } from '../../lib/api'

type Connection =
  | { state: 'loading' }
  | { state: 'connected'; health: BackendHealth }
  | { state: 'failed' }

const statusText = {
  loading: 'Checking backend…',
  connected: 'Connected',
  failed: 'Connection failed',
}

const statusColor = {
  loading: 'bg-slate-400',
  connected: 'bg-emerald-600',
  failed: 'bg-rose-600',
}

export function BackendStatus() {
  const [connection, setConnection] = useState<Connection>({ state: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    api.getHealth(controller.signal).then(
      (health) => {
        if (!controller.signal.aborted) {
          setConnection({ state: 'connected', health })
        }
      },
      () => {
        if (!controller.signal.aborted) {
          setConnection({ state: 'failed' })
        }
      },
    )

    return () => controller.abort()
  }, [attempt])

  function checkAgain() {
    setConnection({ state: 'loading' })
    setAttempt((current) => current + 1)
  }

  return (
    <section className="max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
      <h1 className="text-2xl font-semibold tracking-tight">Backend connection</h1>
      <div role="status" aria-atomic="true" className="mt-6">
        <p className="flex items-center gap-2.5 font-semibold">
          <span aria-hidden="true" className={`size-2.5 rounded-full ${statusColor[connection.state]}`} />
          {statusText[connection.state]}
        </p>
        {connection.state === 'connected' && (
          <p className="mt-2 text-sm text-slate-600">
            {connection.health.service} · v{connection.health.version}
          </p>
        )}
        {connection.state === 'failed' && (
          <p className="mt-2 text-sm text-slate-600">
            Check that the API is running and the frontend API URL is correct, then retry.
          </p>
        )}
      </div>
      <button
        className="mt-6 rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-slate-900 disabled:cursor-wait disabled:bg-slate-200 disabled:text-slate-600"
        disabled={connection.state === 'loading'}
        onClick={checkAgain}
        type="button"
      >
        {connection.state === 'failed' ? 'Retry' : 'Check again'}
      </button>
    </section>
  )
}
