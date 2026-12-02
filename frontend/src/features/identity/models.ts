import type { UserProfile } from '../auth/auth'

export type UserRecord = Omit<UserProfile, 'permissions' | 'department_name'> & { created_at: string }

export interface Department {
  id: string
  name: string
  created_at: string
}

export interface Role {
  code: string
  name: string
}

export interface AuditEvent {
  id: string
  actor_id: string | null
  target_id: string | null
  action: string
  outcome: 'success' | 'failure' | 'denied'
  request_id: string
  created_at: string
}

export const roleNames: Record<string, string> = { admin: 'Admin', it_engineer: 'IT Engineer', employee: 'Employee' }
