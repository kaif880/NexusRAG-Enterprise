import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../../lib/api'
import { HealthContext } from './connection'
import type { Connection } from './connection'

export function HealthProvider({ children }: { children: ReactNode }) {
  const [connection, setConnection] = useState<Connection>({ state: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    api.getHealth(controller.signal).then(
      (health) => { if (!controller.signal.aborted) setConnection({ state: 'connected', health }) },
      () => { if (!controller.signal.aborted) setConnection({ state: 'failed' }) },
    )
    return () => controller.abort()
  }, [attempt])

  function checkAgain() {
    setConnection({ state: 'loading' })
    setAttempt((current) => current + 1)
  }

  return <HealthContext.Provider value={{ connection, checkAgain }}>{children}</HealthContext.Provider>
}
