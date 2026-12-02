import { createContext, useContext } from 'react'
import type { RequestOptions } from '../../lib/api'

export interface UserProfile {
  id: string
  display_name: string
  email: string
  is_active: boolean
  department_id: string | null
  department_name: string | null
  roles: string[]
  permissions: string[]
}

export interface AccessSession {
  access_token: string
  expires_in: number
  user: UserProfile
}

export type AuthState =
  | { kind: 'loading' }
  | { kind: 'unavailable' }
  | { kind: 'guest'; expired: boolean }
  | { kind: 'authenticated'; user: UserProfile }

export type AuthorizedRequest = <T>(path: string, options?: RequestOptions) => Promise<T>

export interface AuthContextValue {
  state: AuthState
  signIn: (email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  retry: () => void
  request: AuthorizedRequest
  refreshProfile: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('AuthProvider is required.')
  return context
}

export function parseProfile(value: unknown): UserProfile {
  if (!value || typeof value !== 'object') throw new Error('Invalid account response.')
  const profile = value as Partial<UserProfile>
  if (
    typeof profile.id !== 'string' || typeof profile.display_name !== 'string' ||
    typeof profile.email !== 'string' || profile.is_active !== true ||
    (profile.department_id !== null && typeof profile.department_id !== 'string') ||
    (profile.department_name !== null && typeof profile.department_name !== 'string') ||
    !Array.isArray(profile.roles) || !profile.roles.every((role) => typeof role === 'string') ||
    !Array.isArray(profile.permissions) || !profile.permissions.every((permission) => typeof permission === 'string')
  ) throw new Error('Invalid account response.')
  return profile as UserProfile
}

export function parseSession(value: unknown): AccessSession {
  if (!value || typeof value !== 'object') throw new Error('Invalid session response.')
  const session = value as Partial<AccessSession>
  if (typeof session.access_token !== 'string' || !session.access_token ||
    typeof session.expires_in !== 'number' || session.expires_in <= 0) {
    throw new Error('Invalid session response.')
  }
  return { access_token: session.access_token, expires_in: session.expires_in, user: parseProfile(session.user) }
}
