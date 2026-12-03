import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { PageHeading } from '../../components/ui'
import { ApiRequestError, errorMessage } from '../../lib/api'
import type { RequestOptions } from '../../lib/api'
import { useAuth } from '../auth/auth'
import { kinds, priorities, severities, statuses } from './models'
import type { Assignee, Department, HistoryEntry, Page, Ticket, TicketDetail } from './models'
import { InvestigationPanel } from './InvestigationPanel'
import './incidents.css'

const endpoint = '/incidents'
const ticketKey = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i
const pageSize = 20
const date = (value: string) => new Date(value).toLocaleString()
const names = { created: 'Created', assigned: 'Assignment changed', classified: 'Classification changed',
  transitioned: 'Status changed', plan_recorded: 'Approved plan recorded' }

function useTicketResource<T>(path: string, revision = 0): { data?: T; error?: string } {
  const { request } = useAuth()
  const key = path + '#' + revision
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>()
  useEffect(() => {
    const controller = new AbortController()
    void request<T>(path, { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) setResult({ key, data })
    }, (error: unknown) => {
      if (!controller.signal.aborted) setResult({ key, error: errorMessage(error, 'Could not load ticket data.') })
    })
    return () => controller.abort()
  }, [request, path, key])
  return result?.key === key ? result : {}
}

function TicketResource<T>({ result, children }: {
  result: { data?: T; error?: string }; children: (data: T) => ReactNode
}) {
  if (result.error) return <p role="alert" className="form-error">{result.error}</p>
  if (!result.data) return <p role="status" className="ticket-body">Loading…</p>
  return children(result.data)
}

function Options({ values }: { values: Record<string, string> }) {
  return Object.entries(values).map(([value, label]) => <option key={value} value={value}>{label}</option>)
}

function Pagination({ page, onChange }: { page: Page<unknown>; onChange: (offset: number) => void }) {
  return <div className="data-pagination">
    <span>{page.total} {page.total === 1 ? 'record' : 'records'}</span>
    <div>
      <button type="button" className="button button--secondary" disabled={!page.offset}
        onClick={() => onChange(Math.max(0, page.offset - page.limit))}>Previous</button>
      <button type="button" className="button button--secondary" disabled={page.offset + page.limit >= page.total}
        onClick={() => onChange(page.offset + page.limit)}>Next</button>
    </div>
  </div>
}

function formValues(event: FormEvent<HTMLFormElement>) {
  event.preventDefault()
  return Object.fromEntries(new FormData(event.currentTarget))
}

function useSave(onSaved: (ticket: TicketDetail) => void) {
  const { request } = useAuth()
  const active = useRef(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [conflict, setConflict] = useState(false)

  async function save(path: string, method: RequestOptions['method'], json: object) {
    if (active.current) return
    active.current = true
    setPending(true)
    setError('')
    setConflict(false)
    try {
      onSaved(await request<TicketDetail>(path, { method, json }))
    } catch (failure) {
      setError(errorMessage(failure, 'Could not save the ticket.'))
      setConflict(failure instanceof ApiRequestError && failure.code === 'incident_version_conflict')
    } finally {
      active.current = false
      setPending(false)
    }
  }
  return { save, pending, error, conflict }
}

export function IncidentsPage() {
  const { state } = useAuth()
  const [revision, setRevision] = useState(0)
  const [filters, setFilters] = useState('')
  const [offset, setOffset] = useState(0)
  const [params, setParams] = useSearchParams()
  const selection = params.get('ticket')
  const selected = selection && ticketKey.test(selection) ? selection : null
  const [creating, setCreating] = useState(false)
  const [notice, setNotice] = useState('')
  const canWrite = state.kind === 'authenticated' && state.user.permissions.includes('incidents:write')
  const records = useTicketResource<Page<Ticket>>(`${endpoint}?limit=${pageSize}&offset=${offset}${filters}`, revision)
  const reload = () => setRevision((current) => current + 1)

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    const query = new URLSearchParams()
    for (const [name, value] of Object.entries(formValues(event))) {
      if (typeof value === 'string' && value.trim()) query.set(name, value.trim())
    }
    setOffset(0)
    setFilters(query.size ? '&' + query.toString() : '')
    reload()
  }

  return <>
    <PageHeading title="Incidents & Tickets" description="Track incidents and support requests through resolution." />
    {notice && <p role="status" className="form-notice">{notice}</p>}
    <div className="management-layout">
      <section className="panel management-card">
        <div className="panel-heading ticket-heading"><h2>Ticket queue</h2>
          {canWrite && <button type="button" className="button button--primary"
            onClick={() => { setParams({}); setCreating(true); setNotice('') }}>New ticket</button>}
        </div>
        <form className="identity-form ticket-form-grid" onSubmit={submitSearch}>
          <label className="ticket-wide">Search tickets<input type="search" name="q" maxLength={120} placeholder="Ticket ID or keywords" /></label>
          <label>Type<select name="kind"><option value="">All types</option><Options values={kinds} /></select></label>
          <label>Status<select name="status"><option value="">All statuses</option><Options values={statuses} /></select></label>
          <label>Severity<select name="severity"><option value="">All severities</option><Options values={severities} /></select></label>
          <label>Priority<select name="priority"><option value="">All priorities</option><Options values={priorities} /></select></label>
          <button type="submit" className="button button--secondary">Search</button>
        </form>
        <TicketResource result={records}>{(page) => <>
          {page.items.length ? <div className="data-scroll" role="region" aria-label="Ticket queue results" tabIndex={0}>
            <table className="data-table"><thead><tr><th scope="col">Ticket</th><th scope="col">Status</th>
              <th scope="col">Severity</th><th scope="col">Priority</th></tr></thead>
              <tbody>{page.items.map((ticket) => <tr key={ticket.id}>
                <td><button type="button" className="button button--secondary"
                  onClick={() => { setParams({ ticket: ticket.id }); setCreating(false); setNotice('') }}
                  aria-pressed={selected === ticket.id}>{ticket.ticket_id}</button>
                  <small className="ticket-label">{ticket.title}</small><small>{ticket.department_name}</small></td>
                <td><span className="record-status">{statuses[ticket.status]}</span></td>
                <td>{severities[ticket.severity]}</td><td>{priorities[ticket.priority]}</td>
              </tr>)}</tbody>
            </table>
          </div> : <p className="ticket-body">No tickets match the search.</p>}
          <Pagination page={page} onChange={setOffset} />
        </>}</TicketResource>
      </section>
      <div className="management-aside">
        {creating && !selected && <CreateTicket close={() => setCreating(false)} onSaved={(ticket) => {
          setCreating(false); setParams({ ticket: ticket.id }); setNotice(`${ticket.ticket_id} created.`); reload()
        }} />}
        {selected && <TicketPanel key={selected} id={selected} revision={revision} canWrite={canWrite}
          onSaved={(ticket) => { setNotice(`${ticket.ticket_id} updated.`); reload() }} reload={reload} />}
      </div>
    </div>
  </>
}

function CreateTicket({ close, onSaved }: { close: () => void; onSaved: (ticket: TicketDetail) => void }) {
  const [q, setQ] = useState('')
  const [department, setDepartment] = useState('')
  const departments = useTicketResource<Page<Department>>(`${endpoint}/departments?limit=50&q=${encodeURIComponent(q)}`)
  const { save, pending, error } = useSave(onSaved)
  return <section className="panel management-card">
    <div className="panel-heading ticket-heading"><h2>New ticket</h2>
      <button type="button" className="button button--secondary" onClick={close} disabled={pending}>Cancel</button></div>
    <form className="identity-form ticket-form-grid" onSubmit={(event) => {
      const values = formValues(event)
      void save(endpoint, 'POST', { ...values, department_id: values.department_id || null })
    }}>
      <label>Type<select name="kind"><Options values={kinds} /></select></label>
      <label><span>Find department</span><input type="search" value={q} maxLength={100} onChange={(event) => {
        setQ(event.target.value); setDepartment('')
      }} disabled={pending} /></label>
      <label className="ticket-wide">Department<select name="department_id" value={department} required
        onChange={(event) => setDepartment(event.target.value)} disabled={pending || !departments.data}>
        <option value="">Choose a department</option>
        {departments.data?.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      {departments.error && <p role="alert" className="form-error ticket-wide">{departments.error}</p>}
      {departments.data && !departments.data.items.length && <p className="form-help ticket-wide">No matching departments.</p>}
      <label className="ticket-wide">Title<input name="title" required maxLength={160} /></label>
      <label className="ticket-wide">Description<textarea name="description" required maxLength={4000} rows={4} /></label>
      <label>Severity<select name="severity" defaultValue="medium"><Options values={severities} /></select></label>
      <label>Priority<select name="priority" defaultValue="p3"><Options values={priorities} /></select></label>
      {error && <p role="alert" className="form-error ticket-wide">{error}</p>}
      <button type="submit" className="button button--primary" disabled={pending || !department}>
        {pending ? 'Creating…' : 'Create ticket'}
      </button>
    </form>
  </section>
}

function TicketPanel({ id, revision, canWrite, onSaved, reload }: {
  id: string; revision: number; canWrite: boolean; onSaved: (ticket: TicketDetail) => void; reload: () => void
}) {
  const { state } = useAuth()
  const permissions = state.kind === 'authenticated' ? state.user.permissions : []
  const canInvestigate = permissions.includes('it:workspace') && permissions.includes('documents:read')
  const path = `${endpoint}/${id}`
  const ticket = useTicketResource<TicketDetail>(path, revision)
  const [offset, setOffset] = useState(0)
  const history = useTicketResource<Page<HistoryEntry>>(`${path}/history?offset=${offset}`, revision)
  return <section className="panel management-card">
    <div className="panel-heading"><h2>Ticket details</h2></div>
    <TicketResource result={ticket}>{(item) => <>
      <div className="ticket-body">
        <h3>{item.ticket_id} · {item.title}</h3>
        <p>{kinds[item.kind]} · {item.department_name} · {statuses[item.status]}</p>
        <p>{severities[item.severity]} severity · {priorities[item.priority]} priority · {item.assignee_name ?? 'Unassigned'}</p>
        <p className="ticket-text">{item.description}</p>
        <small>Updated {date(item.updated_at)}</small>
      </div>
      {canWrite && item.status !== 'closed' &&
        <TicketActions key={`actions-${item.version}`} item={item} path={path} onSaved={(updated) => {
          setOffset(0); onSaved(updated)
        }} reload={reload} />}
      {canInvestigate && <InvestigationPanel key={`investigation-${item.version}`} incidentId={id} />}
      <div className="panel-heading"><h3>Ticket history</h3></div>
      <TicketResource result={history}>{(page) => <>
        <ol className="ticket-history">{page.items.map((entry) => <li key={entry.id}>
          <strong>{names[entry.action]}</strong>
          <p>{entry.actor_name} · {date(entry.created_at)}</p>
          {entry.changes.status?.[1] && <p>{statuses[entry.changes.status[1] as Ticket['status']]}</p>}
          {entry.changes.severity?.[1] && <p>Severity {severities[entry.changes.severity[1] as Ticket['severity']]}</p>}
          {entry.changes.priority?.[1] && <p>Priority {priorities[entry.changes.priority[1] as Ticket['priority']]}</p>}
          {entry.resolution && <p className="ticket-text">{entry.resolution}</p>}
        </li>)}</ol>
        <Pagination page={page} onChange={setOffset} />
      </>}</TicketResource>
    </>}</TicketResource>
  </section>
}

function TicketActions({ item, path, onSaved, reload }: {
  item: TicketDetail; path: string; onSaved: (ticket: TicketDetail) => void; reload: () => void
}) {
  const [q, setQ] = useState('')
  const [assignee, setAssignee] = useState(item.assignee_id ?? '')
  const [status, setStatus] = useState('')
  const people = useTicketResource<Assignee[]>(`${path}/assignees?q=${encodeURIComponent(q)}`)
  const { save, pending, error, conflict } = useSave(onSaved)
  const disabled = pending || conflict
  const options = people.data ?? []
  return <>
    {error && <div className="ticket-body"><p role="alert" className="form-error">{error}</p>
      {conflict && <button type="button" className="button button--secondary" onClick={reload}>Reload ticket</button>}
    </div>}
    <form className="identity-form identity-form--divided ticket-form-grid" onSubmit={(event) => {
      event.preventDefault()
      void save(path + '/assignment', 'PATCH', { version: item.version, assignee_id: assignee || null })
    }}>
      <label>Find assignee<input type="search" value={q} maxLength={100} onChange={(event) => setQ(event.target.value)} /></label>
      <label>Assignee<select name="assignee_id" value={assignee}
        onChange={(event) => setAssignee(event.target.value)} disabled={disabled}>
        <option value="">Unassigned</option>
        {assignee && !options.some((person) => person.id === assignee) &&
          <option value={assignee}>{assignee === item.assignee_id ? item.assignee_name : 'Selected assignee'}</option>}
        {options.map((person) => <option key={person.id} value={person.id}>{person.display_name}</option>)}
      </select></label>
      {people.error && <p role="alert" className="form-error ticket-wide">{people.error}</p>}
      <button type="submit" className="button button--secondary"
        disabled={disabled || assignee === (item.assignee_id ?? '')}>Save assignment</button>
    </form>
    <form className="identity-form identity-form--divided ticket-form-grid" onSubmit={(event) => {
      void save(path + '/classification', 'PATCH', { ...formValues(event), version: item.version })
    }}>
      <label>Severity<select name="severity" defaultValue={item.severity}><Options values={severities} /></select></label>
      <label>Priority<select name="priority" defaultValue={item.priority}><Options values={priorities} /></select></label>
      <button type="submit" className="button button--secondary" disabled={disabled}>Save classification</button>
    </form>
    <form className="identity-form identity-form--divided ticket-form-grid" onSubmit={(event) => {
      const values = formValues(event)
      void save(path + '/status', 'PATCH', { version: item.version, status, resolution: values.resolution || null })
    }}>
      <label className="ticket-wide">Next status<select name="next_status" value={status}
        onChange={(event) => setStatus(event.target.value)} required>
        <option value="">Choose a status</option>
        {item.allowed_statuses.map((value) => <option key={value} value={value}>{statuses[value]}</option>)}
      </select></label>
      {status === 'resolved' && <label className="ticket-wide">Resolution<textarea name="resolution" required maxLength={2000} rows={3} /></label>}
      <button type="submit" className="button button--primary" disabled={disabled || !status}>Update status</button>
    </form>
  </>
}
