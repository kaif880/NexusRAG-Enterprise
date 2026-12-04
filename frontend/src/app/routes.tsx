import { lazy, Suspense } from 'react'
import { ArrowLeft } from 'lucide-react'
import { isRouteErrorResponse, Link, useRouteError } from 'react-router'
import type { RouteObject } from 'react-router'
import { PageHeading } from '../components/ui'
import { AccessDenied, AuthGate, LoginPage } from '../features/auth/AccessPages'
import { useAuth } from '../features/auth/auth'
import { EvaluationPage } from '../features/evaluation/EvaluationPage'
import { AuditPage } from '../features/identity/AuditPage'
import { DepartmentsPage } from '../features/identity/DepartmentsPage'
import { ProfilePage } from '../features/identity/ProfilePage'
import { UsersPage } from '../features/identity/UsersPage'
import { OverviewPage } from '../features/overview/OverviewPage'
import { SettingsPage } from '../features/preferences/SettingsPage'
import { canOpenModule, modules } from './modules'
import type { AppModule } from './modules'
import { AppShell } from './shell/AppShell'

const readyPages = {
  overview: OverviewPage,
  assistant: lazy(() => import('../features/assistant/AssistantPage').then(module => ({ default: module.AssistantPage }))),
  knowledge: lazy(() => import('../features/knowledge/KnowledgePage').then(module => ({ default: module.KnowledgePage }))),
  search: lazy(() => import('../features/search/SearchPage').then(module => ({ default: module.SearchPage }))),
  settings: SettingsPage,
  security: AuditPage,
  users: UsersPage,
  departments: DepartmentsPage,
  profile: ProfilePage,
  workflows: lazy(() => import('../features/workflows/WorkflowsPage').then(module => ({ default: module.WorkflowsPage }))),
  incidents: lazy(() => import('../features/incidents/IncidentsPage').then(module => ({ default: module.IncidentsPage }))),
  approvals: lazy(() => import('../features/incidents/ApprovalsPage').then(module => ({ default: module.ApprovalsPage }))),
  observability: lazy(() => import('../features/observability/ObservabilityPage').then(module => ({ default: module.ObservabilityPage }))),
  evaluation: EvaluationPage,
}

function ModulePage({ module }: { module: AppModule }) {
  const { state } = useAuth()
  if (state.kind !== 'authenticated' || !canOpenModule(module, state.user.permissions)) return <AccessDenied />
  const Page = readyPages[module.id]
  return <Suspense fallback={<p role="status">Loading page…</p>}><Page /></Suspense>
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
