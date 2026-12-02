import {
  Activity, BookOpen, Building2, ClipboardCheck, FlaskConical, LayoutGrid, MessageSquareText,
  Search, Settings2, ShieldCheck, Ticket, UserRound, UsersRound, Workflow,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export const sections = ['Workspace', 'Administration'] as const

interface ModuleDefinition {
  id: string
  path: string
  title: string
  section: typeof sections[number]
  icon: LucideIcon
  summary: string
  accent?: 'blue' | 'teal' | 'violet' | 'amber'
  capabilities?: readonly string[]
}

export const modules = [
  { id: 'overview', path: '/', title: 'Overview', section: 'Workspace', icon: LayoutGrid,
    summary: 'Check platform connectivity and find workspace modules.' },
  { id: 'assistant', path: '/assistant', title: 'AI Assistant', section: 'Workspace', icon: MessageSquareText,
    summary: 'Ask questions against company knowledge and review cited sources.', accent: 'blue' },
  { id: 'knowledge', path: '/knowledge-base', title: 'Knowledge Base', section: 'Workspace', icon: BookOpen,
    summary: 'Organize documents, metadata, and ingestion status.', accent: 'teal' },
  { id: 'search', path: '/search', title: 'Intelligent Search', section: 'Workspace', icon: Search,
    summary: 'Find relevant passages with keyword and semantic search.', accent: 'violet',
    capabilities: ['Keyword and semantic search', 'Relevance ranking and filters', 'Source and version details'] },
  { id: 'incidents', path: '/incidents', title: 'Incidents & Tickets', section: 'Workspace', icon: Ticket,
    summary: 'Investigate incidents and follow support tickets through resolution.', accent: 'amber',
    capabilities: ['Incident investigation', 'Support ticket tracking', 'Resolution history'] },
  { id: 'workflows', path: '/workflows', title: 'AI Workflows', section: 'Workspace', icon: Workflow,
    summary: 'Review how agent tasks, tools, and approvals fit together.', accent: 'blue',
    capabilities: ['Agent workflow orchestration', 'Allowlisted MCP tools', 'Execution history'] },
  { id: 'approvals', path: '/approvals', title: 'Approvals', section: 'Workspace', icon: ClipboardCheck,
    summary: 'Review proposed actions before they change operational data.', accent: 'teal',
    capabilities: ['Approval queue', 'Evidence and proposed changes', 'Decision history'] },
  { id: 'evaluation', path: '/evaluation', title: 'AI Evaluation', section: 'Administration', icon: FlaskConical,
    summary: 'Assess retrieval relevance, answer quality, and citation accuracy.',
    capabilities: ['Evaluation datasets', 'Grounding and citation checks', 'Evaluation run comparisons'] },
  { id: 'observability', path: '/observability', title: 'Observability', section: 'Administration', icon: Activity,
    summary: 'Inspect request traces, latency, usage, and model costs.',
    capabilities: ['Request and workflow traces', 'Latency and usage monitoring', 'Model cost reporting'] },
  { id: 'security', path: '/security', title: 'Security & Audit', section: 'Administration', icon: ShieldCheck,
    summary: 'Review recorded security events and administrator changes.' },
  { id: 'users', path: '/users', title: 'User Management', section: 'Administration', icon: UsersRound,
    summary: 'Manage accounts, status, departments, and role assignments.' },
  { id: 'departments', path: '/departments', title: 'Departments', section: 'Administration', icon: Building2,
    summary: 'Manage organizational departments for user assignments.' },
  { id: 'profile', path: '/profile', title: 'My profile', section: 'Administration', icon: UserRound,
    summary: 'View your account and role assignments.' },
  { id: 'settings', path: '/settings', title: 'Settings', section: 'Administration', icon: Settings2,
    summary: 'Configure preferences for this browser.' },
] as const satisfies readonly ModuleDefinition[]

export type AppModule = (typeof modules)[number]
export type ModuleId = AppModule['id']

const modulePermissions: Partial<Record<ModuleId, string>> = {
  knowledge: 'documents:read',
  incidents: 'it:workspace', workflows: 'it:workspace', approvals: 'it:workspace',
  evaluation: 'administration:preview', observability: 'administration:preview',
  security: 'audit:read', users: 'users:manage', departments: 'departments:manage',
}

export function canOpenModule(module: AppModule, permissions: readonly string[]): boolean {
  const required = modulePermissions[module.id] ?? 'workspace:access'
  return permissions.includes(required)
}
