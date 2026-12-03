import { useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { EmptyState, PageHeading } from '../../components/ui'
import { DataTable, Pagination, ResourceStatus } from './IdentityUi'
import type { AuditEvent } from './models'
import { useResource } from './useResource'
import type { Page } from './useResource'

export function AuditPage() {
  const [offset, setOffset] = useState(0)
  const [category, setCategory] = useState('')
  const audit = useResource<Page<AuditEvent>>('/audit-logs?limit=20&offset=' + offset + (category ? '&category=' + category : ''))
  return <>
    <PageHeading title="Security & Audit" description="Review authentication, access, approvals, and AI governance events." />
    <section className="panel management-card" aria-labelledby="audit-heading">
      <div className="panel-heading audit-heading">
        <h2 id="audit-heading">Audit log</h2>
        <button className="button button--secondary" type="button" onClick={audit.reload}>Refresh</button>
      </div>
      <div className="identity-form">
        <label>Event category<select value={category} onChange={event => { setCategory(event.target.value); setOffset(0) }}>
          <option value="">All events</option><option value="ai">AI governance and tools</option>
          <option value="approvals">Approvals</option>
        </select></label>
      </div>
      {!audit.data ? <ResourceStatus error={audit.error} retry={audit.reload} /> : <>
        {audit.data.items.length ? <DataTable title="Security events" columns={['Time', 'Action', 'Outcome', 'Actor', 'Target', 'Request ID']}>
          {audit.data.items.map((event) => <tr key={event.id}>
            <td><time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time></td>
            <td><strong>{event.action.replaceAll('_', ' ')}</strong></td>
            <td><span className="record-status" data-state={event.outcome}>{event.outcome}</span></td>
            <td>{event.actor_id ? <code>{event.actor_id}</code> : '—'}</td>
            <td>{event.target_id ? <code>{event.target_id}</code> : '—'}</td>
            <td><code>{event.request_id}</code></td>
          </tr>)}
        </DataTable> : <EmptyState icon={ShieldCheck} title="No events recorded" description="Security events will appear here as they are recorded." />}
        <Pagination page={audit.data} change={setOffset} />
      </>}
    </section>
  </>
}
