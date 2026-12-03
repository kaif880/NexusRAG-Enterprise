export const kinds = { incident: 'Incident', support: 'Support request' }
export const severities = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low' }
export const priorities = { p1: 'P1', p2: 'P2', p3: 'P3', p4: 'P4' }
export const statuses = { open: 'Open', in_progress: 'In progress', resolved: 'Resolved', closed: 'Closed' }

export type Page<T> = { items: T[]; total: number; offset: number; limit: number }
export type Department = { id: string; name: string }
export type Assignee = { id: string; display_name: string }
export type Ticket = {
  id: string
  ticket_id: string
  kind: keyof typeof kinds
  title: string
  severity: keyof typeof severities
  priority: keyof typeof priorities
  status: keyof typeof statuses
  department_id: string
  department_name: string
  assignee_id: string | null
  assignee_name: string | null
  updated_at: string
}
export type TicketDetail = Ticket & {
  description: string
  version: number
  allowed_statuses: Ticket['status'][]
}
export type HistoryEntry = {
  id: number
  actor_name: string
  request_id: string
  action: 'created' | 'assigned' | 'classified' | 'transitioned' | 'plan_recorded'
  changes: Record<string, [string | null, string | null]>
  resolution: string | null
  created_at: string
}
