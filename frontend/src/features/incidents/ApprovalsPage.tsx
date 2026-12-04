import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { PageHeading } from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { useAuth } from '../auth/auth'
import { ResourceStatus } from '../identity/IdentityUi'
import { SourceCitations } from '../knowledge/SourceCitations'
import type { Citation } from '../knowledge/SourceCitations'
import './incidents.css'

const statuses = ['pending', 'approved', 'rejected', 'expired', 'executed', 'failed'] as const
const recommendations: Record<string, string> = {
  refresh_client_session: 'Refresh client session',
  restore_approved_configuration: 'Restore approved configuration',
  restore_known_good_release: 'Restore known-good release',
}
const outcomes: Record<string, string> = {
  plan_recorded: 'The approved plan was recorded in ticket history.',
  stale_scope_or_evidence: 'The ticket, access, or evidence changed. Run a new investigation.',
}
type ApprovalAction = 'approve' | 'reject' | 'execute'
type ApprovalStatus = typeof statuses[number]
type Approval = {
  id: string; incident_id: string; ticket_id: string; recommendation: string; risk: string;
  state: ApprovalStatus; expires_at: string; outcome: string | null; requester_id: string; approver_id: string | null;
}
type ApprovalDetail = Approval & {
  incident_version: number; step: string; prerequisites: string[]; verification: string[];
  rollback: string | null; evidence_current: boolean; available_actions: ApprovalAction[];
  evidence: Array<({ kind: 'document' } & Citation | {
    kind: 'resolution'; id: number; incident_id: string; ticket_id: string; title: string;
  }) & { excerpt: string }>;
}
type Queue = { items: Approval[]; total: number; limit: number; offset: number }

function useApprovalData<T>(path: string, revision: number): { data?: T; error?: string } {
  const { request } = useAuth()
  const key = path + '#' + revision
  const [value, setValue] = useState<{ key: string; data?: T; error?: string }>()
  useEffect(() => {
    const controller = new AbortController()
    void request<T>(path, { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) setValue({ key, data })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setValue({ key, error: errorMessage(error, 'Could not load approvals.') })
    })
    return () => controller.abort()
  }, [path, revision, key, request])
  return value?.key === key ? value : {}
}

export function ApprovalsPage() {
  const [params, setParams] = useSearchParams()
  const selected = params.get('proposal')
  const [state, setState] = useState('')
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const reload = () => setRevision(value => value + 1)
  const { data, error } = useApprovalData<Queue>(
    '/approvals?' + new URLSearchParams({ offset: String(offset), ...(state ? { state } : {}) }), revision,
  )
  return <>
    <PageHeading title="Approvals" description="Review evidence-backed plans before recording them on a ticket." />
    <div className="management-layout">
      <section className="panel management-card">
        <div className="panel-heading"><h2>Approval queue</h2></div>
        <div className="identity-form"><label>State<select value={state} onChange={event => {
          setState(event.target.value); setOffset(0)
        }}><option value="">All states</option>{statuses.map(value =>
          <option key={value} value={value}>{value}</option>)}</select></label></div>
        {error && <ResourceStatus error={error} retry={reload} />}
        {!data && !error && <p className="ticket-body" role="status">Loading approvals…</p>}
        {data && (data.items.length === 0 ? <p className="ticket-body">No proposals in this view.</p> :
          <div className="data-scroll" tabIndex={0} role="region" aria-label="Approval results">
            <table className="data-table"><thead><tr><th scope="col">Ticket</th><th scope="col">Proposed plan</th>
              <th scope="col">State</th></tr></thead><tbody>{data.items.map(item => <tr key={item.id}>
                <td><button type="button" className="button button--secondary"
                  onClick={() => setParams({ proposal: item.id })}>{item.ticket_id}</button></td>
                <td>{recommendations[item.recommendation]}</td><td><span className="record-status">{item.state}</span></td>
              </tr>)}</tbody></table>
          </div>)}
        {data && <div className="data-pagination"><span>{data.total} proposals</span><div>
          <button type="button" className="button button--secondary" disabled={!offset}
            onClick={() => setOffset(Math.max(0, offset - data.limit))}>Previous</button>
          <button type="button" className="button button--secondary" disabled={offset + data.limit >= data.total}
            onClick={() => setOffset(offset + data.limit)}>Next</button>
        </div></div>}
      </section>
      {selected && /^[0-9a-f-]{36}$/i.test(selected) &&
        <Review key={selected} id={selected} revision={revision} reload={reload} />}
    </div>
  </>
}

function Review({ id, revision, reload }: { id: string; revision: number; reload: () => void }) {
  const { request } = useAuth()
  const path = '/approvals/' + id
  const { data, error } = useApprovalData<ApprovalDetail>(path, revision)
  const [feedback, setFeedback] = useState('')
  const [busy, setBusy] = useState(false)
  const running = useRef(false)
  async function act(action: ApprovalAction) {
    if (running.current) return
    running.current = true
    setFeedback('')
    setBusy(true)
    try {
      await request<Approval>(path + '/' + action, { method: 'POST' })
      reload()
    } catch (error) {
      setFeedback(errorMessage(error, 'Could not update the proposal.'))
      reload()
    } finally {
      running.current = false
      setBusy(false)
    }
  }
  return <section className="panel management-card">
    <div className="panel-heading"><h2>Proposal review</h2></div>
    {error && <ResourceStatus error={error} retry={reload} />}
    {feedback && <p className="form-error" role="alert">{feedback}</p>}
    {!data && !error && <p className="ticket-body" role="status">Loading proposal…</p>}
    {data && <div className="ticket-body ticket-report">
      <Link to={'/incidents?' + new URLSearchParams({ ticket: data.incident_id })}>{data.ticket_id}</Link>
      <p><strong>{recommendations[data.recommendation]}</strong> · {data.risk} risk · {data.state}</p>
      <p>Ticket version {data.incident_version} · Expires {new Date(data.expires_at).toLocaleString()}</p>
      {data.outcome && <p role="status">{outcomes[data.outcome]}</p>}
      <h3>Manual plan</h3><p>{data.step}</p>
      <h4>Prerequisites</h4><ul>{data.prerequisites.map(item => <li key={item}>{item}</li>)}</ul>
      <h4>Verification</h4><ul>{data.verification.map(item => <li key={item}>{item}</li>)}</ul>
      {data.rollback && <p><strong>Rollback</strong> · {data.rollback}</p>}
      <h3>Evidence</h3>
      {!data.evidence_current && <p>The proposal is no longer current for this ticket or evidence.</p>}
      <ul>{data.evidence.map(source => <li key={source.kind === 'document' ? source.chunk_id : source.id}>
        {source.kind === 'document' ? <SourceCitations citations={[source]} /> :
          <Link to={'/incidents?' + new URLSearchParams({ ticket: source.incident_id })}>{source.ticket_id} · {source.title}</Link>}
        <p className="ticket-text">{source.excerpt}</p>
      </li>)}</ul>
      {data.available_actions.length > 0 && <div className="identity-action-row">{data.available_actions.map(action =>
        <button key={action} type="button" className="button button--secondary" disabled={busy}
          onClick={() => void act(action)}>{{
            approve: 'Approve plan', reject: 'Reject plan', execute: 'Record approved plan',
          }[action]}</button>)}</div>}
    </div>}
  </section>
}
