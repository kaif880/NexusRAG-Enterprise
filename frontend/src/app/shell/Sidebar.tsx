import { Layers3, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react'
import { Link, NavLink } from 'react-router'
import { Modal } from '../../components/Modal'
import { Hint, IconButton } from '../../components/ui'
import { useAuth } from '../../features/auth/auth'
import { canOpenModule, modules, sections } from '../modules'

function Brand({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <Link to="/" className="brand" aria-label="NexusRAG Enterprise home" onClick={onNavigate}>
      <span className="brand__mark"><Layers3 size={21} strokeWidth={2.25} aria-hidden="true" /></span>
      <span className="brand__wordmark"><strong>NexusRAG</strong><small>Enterprise</small></span>
    </Link>
  )
}

function SidebarNav({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { state } = useAuth()
  const allowed = state.kind === 'authenticated' ? modules.filter((module) => canOpenModule(module, state.user.permissions)) : []
  return (
    <nav className="sidebar-nav" aria-label="Main navigation">
      {sections.map((section) => (
        <div className="sidebar-group" key={section}>
          <p className="sidebar-group__heading">{section}</p>
          <ul>
            {allowed.filter((module) => module.section === section).map(({ icon: Icon, id, path, title }) => {
              const link = (
                <NavLink to={path} end={id === 'overview'} className="sidebar-link" aria-label={title}
                  onClick={onNavigate}>
                  <Icon size={18} aria-hidden="true" />
                  <span>{title}</span>
                </NavLink>
              )
              return <li key={id}>{collapsed ? <Hint label={title} side="right">{link}</Hint> : link}</li>
            })}
          </ul>
        </div>
      ))}
    </nav>
  )
}

export function DesktopSidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const label = collapsed ? 'Expand sidebar' : 'Collapse sidebar'
  const Icon = collapsed ? PanelLeftOpen : PanelLeftClose
  return (
    <aside className="desktop-sidebar sidebar" id="desktop-sidebar">
      <div className="sidebar__header"><Brand /></div>
      <SidebarNav collapsed={collapsed} />
      <div className="sidebar__footer">
        <Hint label={label} side="right">
          <button type="button" className="sidebar-link sidebar-toggle" aria-label={label}
            aria-controls="desktop-sidebar" aria-expanded={!collapsed} onClick={onToggle}>
            <Icon size={18} aria-hidden="true" /><span>{label}</span>
          </button>
        </Hint>
      </div>
    </aside>
  )
}

export function MobileDrawer({ open, onDismiss }: { open: boolean; onDismiss: () => void }) {
  return (
    <Modal id="mobile-navigation" open={open} onDismiss={onDismiss} labelId="mobile-navigation-heading"
      className="mobile-drawer">
      <div className="sidebar mobile-drawer__inner">
        <div className="sidebar__header">
          <h2 className="sr-only" id="mobile-navigation-heading">Navigation</h2>
          <Brand onNavigate={onDismiss} />
          <IconButton label="Close navigation" icon={X} onClick={onDismiss} />
        </div>
        <SidebarNav onNavigate={onDismiss} />
      </div>
    </Modal>
  )
}
