import { createContext, useContext } from 'react'
import type { BackendHealth } from '../../lib/api'

export type Connection =
  | { state: 'loading' }
  | { state: 'connected'; health: BackendHealth }
  | { state: 'failed' }

export const HealthContext = createContext<{ connection: Connection; checkAgain: () => void } | null>(null)

export function useConnection() {
  const value = useContext(HealthContext)
  if (!value) throw new Error('HealthProvider is required.')
  return value
}
