import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { errorMessage } from '../../lib/api'
import { useAuth } from '../auth/auth'
import { SourceCitations } from '../knowledge/SourceCitations'
import type { Citation } from '../knowledge/SourceCitations'
import { priorities, severities, statuses } from './models'
import type { Ticket } from './models'

type ReportTicket = Pick<Ticket, 'id' | 'ticket_id' | 'title' | 'status' | 'severity' | 'priority'> & {
  description: string
}
type Evidence = { id: number; source: ({ kind: 'document' } & Citation | {
  kind: 'resolution'; incident_id: string; ticket_id: string; title: string
}) & { excerpt: string } }
type Report = {
  status: 'hypotheses_available' | 'insufficient_evidence' | 'analysis_unavailable'
  incident: ReportTicket
  related_incidents: ReportTicket[]
  evidence: Evidence[]
  hypotheses: Array<{ category: keyof typeof categories; evidence_id: number; quote: string; diagnostic_step: string }>
  recommendations: Array<{
    action: string; priority: number; risk: 'low' | 'moderate' | 'high'; step: string
    prerequisites: string[]; verification: string[]; rollback: string | null
    evidence_id: number; quote: string
    review_receipt?: string | null
  }>
}
type State = { kind: 'idle' | 'pending' | 'cancelled' } |
  { kind: 'error'; message: string } | { kind: 'complete'; report: Report }

const categories = {
  connectivity: 'Connectivity', access: 'Identity or access', configuration: 'Configuration',
  service_availability: 'Service availability', capacity: 'Capacity', dependency: 'Dependency',
}
const risks = { low: 'Low', moderate: 'Moderate', high: 'High' }
const incidentLink = (id: string) => '/incidents?' + new URLSearchParams({ ticket: id })

export function InvestigationPanel({ incidentId }: { incidentId: string }) {
  const { request } = useAuth()
  const [state, setState] = useState<State>({ kind: 'idle' })
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => { active.current?.abort(); active.current = null }, [])

  async function investigate() {
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    setState({ kind: 'pending' })
    try {
      const result = await request<{ result: { action: 'investigate'; data: Report } }>('/agents/run', {
        method: 'POST', json: { action: 'investigate', incident_id: incidentId },
        signal: controller.signal, timeoutMs: 215_000,
      })
      if (active.current === controller) setState({ kind: 'complete', report: result.result.data })
    } catch (error) {
      if (active.current === controller) setState({ kind: 'error', message: errorMessage(error,
        error instanceof Error && error.name === 'TimeoutError' ? 'Investigation timed out.' : 'Investigation failed.') })
    } finally {
      if (active.current === controller) active.current = null
    }
  }

  function cancel() {
    const controller = active.current
    if (!controller) return
    active.current = null
    controller.abort()
    setState({ kind: 'cancelled' })
  }

  return <section className="ticket-body ticket-investigation" aria-label="Incident investigation">
    <h3>Investigation</h3>
    <div className="identity-action-row">
      <button className="button button--secondary" type="button" disabled={state.kind === 'pending'}
        onClick={() => void investigate()}>{state.kind === 'error' || state.kind === 'cancelled'
          ? 'Retry investigation' : 'Investigate incident'}</button>
      {state.kind === 'pending' && <button className="button button--secondary" type="button"
        onClick={cancel}>Cancel investigation</button>}
    </div>
    {state.kind === 'pending' && <p role="status">Gathering evidence and preparing the report…</p>}
    {state.kind === 'cancelled' && <p role="status">Investigation cancelled.</p>}
    {state.kind === 'error' && <p role="alert" className="form-error">{state.message}</p>}
    {state.kind === 'complete' && <InvestigationReport data={state.report} />}
  </section>
}

function InvestigationReport({ data }: { data: Report }) {
  const evidenceAnchor = (id: number) => `investigation-${data.incident.id}-evidence-${id}`
  return <div className="ticket-report">
    <h4>Verified ticket summary</h4>
    <p>{data.incident.ticket_id} · {statuses[data.incident.status]} · {severities[data.incident.severity]} severity · {priorities[data.incident.priority]}</p>
    <p className="ticket-text"><strong>Reported description</strong> · {data.incident.description}</p>
    {data.status === 'insufficient_evidence' && <p role="status">Insufficient evidence to suggest a cause.</p>}
    {data.status === 'analysis_unavailable' && <p role="status">Local analysis is unavailable. Retrieved evidence is shown below.</p>}
    {data.hypotheses.length > 0 && <>
      <h4>Possible causes</h4>
      <p>These hypotheses require human verification.</p>
      <ul>{data.hypotheses.map((item) => <li key={item.category}>
        <strong>{categories[item.category]}</strong>
        <p>Evidence {item.evidence_id} · “{item.quote}”</p>
        <p>Suggested diagnostic step · {item.diagnostic_step}</p>
      </li>)}</ul>
    </>}
    <h4>Proposed resolution actions</h4>
    {data.recommendations.length ? <>
      <p>Review each proposal before making a change.</p>
      <ol>{data.recommendations.map((item) => <li key={item.action}>
        <strong>Priority {item.priority} · {risks[item.risk]} risk</strong>
        <p>{item.step}</p>
        <p><a href={'#' + evidenceAnchor(item.evidence_id)}>Supporting evidence {item.evidence_id}</a> · “{item.quote}”</p>
        <p><strong>Prerequisites</strong></p>
        <ul>{item.prerequisites.map(text => <li key={text}>{text}</li>)}</ul>
        <p><strong>Verification</strong></p>
        <ul>{item.verification.map(text => <li key={text}>{text}</li>)}</ul>
        {item.rollback && <p><strong>Rollback</strong> · {item.rollback}</p>}
        {item.review_receipt && <SubmitForReview receipt={item.review_receipt} />}
      </li>)}</ol>
    </> : <p>{data.status === 'analysis_unavailable' ? 'Local analysis is required to assess possible actions.'
      : 'The available evidence does not support a resolution recommendation.'}</p>}
    {data.evidence.length > 0 && <>
      <h4>Supporting evidence</h4>
      <ul>{data.evidence.map(({ id, source }) => <li key={id} id={evidenceAnchor(id)}>
        <strong>Evidence {id}</strong>
        {source.kind === 'document' ? <SourceCitations citations={[source]} /> :
          <p><Link to={incidentLink(source.incident_id)}>{source.ticket_id} · {source.title}</Link> · recorded resolution</p>}
        <p className="ticket-text">{source.excerpt}</p>
      </li>)}</ul>
    </>}
    {data.related_incidents.length > 0 && <>
      <h4>Related resolved tickets</h4>
      <ul>{data.related_incidents.map((item) => <li key={item.id}>
        <Link to={incidentLink(item.id)}>{item.ticket_id} · {item.title}</Link>
      </li>)}</ul>
    </>}
  </div>
}

function SubmitForReview({ receipt }: { receipt: string }) {
  const { request, state } = useAuth()
  const [pending, setPending] = useState(false)
  const [proposal, setProposal] = useState('')
  const [error, setError] = useState('')
  const inFlight = useRef(false)
  if (state.kind !== 'authenticated' || !state.user.permissions.includes('approvals:request')) return null
  async function submit() {
    if (inFlight.current) return
    inFlight.current = true
    setPending(true)
    setError('')
    try {
      const result = await request<{ id: string }>('/approvals', { method: 'POST', json: { receipt } })
      setProposal(result.id)
    } catch (error) {
      setError(errorMessage(error, 'Could not submit the proposal.'))
    } finally {
      inFlight.current = false
      setPending(false)
    }
  }
  return <>
    {proposal ? <Link to={'/approvals?' + new URLSearchParams({ proposal })}>Open approval request</Link> :
      <button type="button" className="button button--secondary" disabled={pending} onClick={() => void submit()}>
        {pending ? 'Submitting…' : 'Submit for approval'}
      </button>}
    {error && <p className="form-error" role="alert">{error}</p>}
  </>
}
