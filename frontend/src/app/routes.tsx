import { ArrowLeft } from 'lucide-react'
import { isRouteErrorResponse, Link, useRouteError } from 'react-router'
import type { RouteObject } from 'react-router'
import { PageHeading } from '../components/ui'
import { AssistantPage } from '../features/assistant/AssistantPage'
import { AccessDenied, AuthGate, LoginPage } from '../features/auth/AccessPages'
import { useAuth } from '../features/auth/auth'
import { IncidentsPage } from '../features/incidents/IncidentsPage'
import { ApprovalsPage } from '../features/incidents/ApprovalsPage'
import { AuditPage } from '../features/identity/AuditPage'
import { DepartmentsPage } from '../features/identity/DepartmentsPage'
import { ProfilePage } from '../features/identity/ProfilePage'
import { UsersPage } from '../features/identity/UsersPage'
import { KnowledgePage } from '../features/knowledge/KnowledgePage'
import { OverviewPage } from '../features/overview/OverviewPage'
import { ObservabilityPage } from '../features/observability/ObservabilityPage'
import { SettingsPage } from '../features/preferences/SettingsPage'
import { SearchPage } from '../features/search/SearchPage'
import { WorkflowsPage } from '../features/workflows/WorkflowsPage'
import { ModulePreview } from '../features/preview/ModulePreview'
import { canOpenModule, modules } from './modules'
import type { AppModule } from './modules'
import { AppShell } from './shell/AppShell'

const readyPages = {
  overview: OverviewPage,
  assistant: AssistantPage,
  knowledge: KnowledgePage,
  search: SearchPage,
  settings: SettingsPage,
  security: AuditPage,
  users: UsersPage,
  departments: DepartmentsPage,
  profile: ProfilePage,
  workflows: WorkflowsPage,
  incidents: IncidentsPage,
  approvals: ApprovalsPage,
  observability: ObservabilityPage,
}

function ModulePage({ module }: { module: AppModule }) {
  const { state } = useAuth()
  if (state.kind !== 'authenticated' || !canOpenModule(module, state.user.permissions)) return <AccessDenied />
  if ('capabilities' in module) return <ModulePreview module={module} />
  const Page = readyPages[module.id]
  return <Page />
}

function UnavailablePage({ missing }: { missing: boolean }) {
  return (
    <div className="unavailable-page">
      <PageHeading title={missing ? 'Page not found' : 'Page temporarily unavailable'}
        description={missing ? 'Check the address or choose a page from the navigation.' :
          'Something went wrong while opening this page. Return to Overview to continue.'} />
      <Link className="button button--primary" to="/"><ArrowLeft size={16} aria-hidden="true" />Back to Overview</Link>
    </div>
  )
}

export function RouteError() {
  const error = useRouteError()
  return <UnavailablePage missing={isRouteErrorResponse(error) && error.status === 404} />
}

export const appRoutes: RouteObject[] = [
  {
    path: '/',
    element: <AuthGate><AppShell /></AuthGate>,
    errorElement: <main className="content"><RouteError /></main>,
    children: [
      ...modules.map((module): RouteObject => ({
        ...(module.id === 'overview' ? { index: true } : { path: module.path }),
        element: <ModulePage module={module} />,
        errorElement: <RouteError />,
        handle: module,
      })),
      { path: '*', element: <UnavailablePage missing /> },
    ],
  },
  { path: '/login', element: <LoginPage />, errorElement: <main className="content"><RouteError /></main> },
]
