import { ArrowLeft } from 'lucide-react'
import { isRouteErrorResponse, Link, useRouteError } from 'react-router'
import type { RouteObject } from 'react-router'
import { PageHeading } from '../components/ui'
import { AssistantPage } from '../features/assistant/AssistantPage'
import { KnowledgePage } from '../features/knowledge/KnowledgePage'
import { OverviewPage } from '../features/overview/OverviewPage'
import { SettingsPage } from '../features/preferences/SettingsPage'
import { ModulePreview } from '../features/preview/ModulePreview'
import { modules } from './modules'
import type { AppModule } from './modules'
import { AppShell } from './shell/AppShell'

const readyPages = {
  overview: OverviewPage,
  assistant: AssistantPage,
  knowledge: KnowledgePage,
  settings: SettingsPage,
}

function modulePage(module: AppModule) {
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
    element: <AppShell />,
    errorElement: <main className="content"><RouteError /></main>,
    children: [
      ...modules.map((module): RouteObject => ({
        ...(module.id === 'overview' ? { index: true } : { path: module.path }),
        element: modulePage(module),
        errorElement: <RouteError />,
        handle: module,
      })),
      { path: '*', element: <UnavailablePage missing /> },
    ],
  },
]
