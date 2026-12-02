import { useState } from 'react'
import { Info } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { ComponentPropsWithoutRef, ReactNode } from 'react'

export function PreviewBadge() {
  return <span className="preview-badge">Preview</span>
}

export function PageHeading({ title, description, preview }: {
  title: string
  description: string
  preview?: boolean
}) {
  return (
    <header className="page-heading">
      <div className="page-heading__title"><h1>{title}</h1>{preview && <PreviewBadge />}</div>
      <p>{description}</p>
    </header>
  )
}

export function IconTile({ icon: Icon, accent = 'blue' }: { icon: LucideIcon; accent?: string }) {
  return <span className="icon-tile" data-accent={accent}><Icon size={19} aria-hidden="true" /></span>
}

export function PreviewNotice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="preview-notice">
      <Info aria-hidden="true" size={19} />
      <div><p className="preview-notice__title">{title}</p><p>{children}</p></div>
    </div>
  )
}

export function EmptyState({ icon, title, description }: {
  icon: LucideIcon
  title: string
  description: string
}) {
  return (
    <div className="empty-state">
      <IconTile icon={icon} accent="neutral" />
      <p className="empty-state__title">{title}</p>
      <p>{description}</p>
    </div>
  )
}

export function Hint({ label, children, side = 'bottom' }: {
  label: string
  children: ReactNode
  side?: 'bottom' | 'right'
}) {
  const [dismissed, setDismissed] = useState(false)

  return (
    <span className="hint" data-side={side} data-dismissed={dismissed}
      onBlur={() => setDismissed(false)} onPointerEnter={() => setDismissed(false)}
      onKeyDown={(event) => { if (event.key === 'Escape') setDismissed(true) }}>
      {children}
      <span className="hint__label" aria-hidden="true">{label}</span>
    </span>
  )
}

export function IconButton({ label, icon: Icon, className = '', ...props }:
  Omit<ComponentPropsWithoutRef<'button'>, 'children' | 'aria-label'> & { label: string; icon: LucideIcon }) {
  return (
    <Hint label={label}>
      <button {...props} type="button" aria-label={label} className={`icon-button ${className}`}>
        <Icon aria-hidden="true" size={19} />
      </button>
    </Hint>
  )
}
