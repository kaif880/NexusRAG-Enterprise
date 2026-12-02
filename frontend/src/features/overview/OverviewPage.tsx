import { Activity, ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router'
import { canOpenModule, modules } from '../../app/modules'
import { EmptyState, IconTile, PageHeading, PreviewBadge } from '../../components/ui'
import { BackendStatus } from '../health/BackendStatus'
import { useAuth } from '../auth/auth'

export function OverviewPage() {
  const { state } = useAuth()
  const visibleModules = state.kind === 'authenticated' ? modules.filter((module) => canOpenModule(module, state.user.permissions)) : []
  return (
    <div className="overview">
      <PageHeading title="Workspace overview"
        description="One workspace for enterprise knowledge, AI workflows, and IT operations." />
      <BackendStatus />

      <section className="overview__modules" aria-labelledby="workspace-modules">
        <header className="section-heading">
          <h2 id="workspace-modules">Workspace modules</h2>
          <p>Explore the planned capabilities and available interface previews.</p>
        </header>
        <div className="module-grid">
          {visibleModules.filter((module) => 'accent' in module).map((module) => (
            <Link className="panel module-card" to={module.path} key={module.id}>
              <div className="module-card__top"><IconTile icon={module.icon} accent={module.accent} /><PreviewBadge /></div>
              <div className="module-card__title"><h3>{module.title}</h3><ArrowUpRight size={16} aria-hidden="true" /></div>
              <p>{module.summary}</p>
            </Link>
          ))}
        </div>
      </section>

      <section className="overview__activity" aria-labelledby="activity-heading">
        <header className="section-heading"><h2 id="activity-heading">Recent activity</h2></header>
        <div className="panel activity-panel">
          <EmptyState icon={Activity} title="No activity feed available"
            description="Workflow activity will appear here when execution history is available." />
        </div>
      </section>
    </div>
  )
}
