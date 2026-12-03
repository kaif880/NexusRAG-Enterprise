import { useEffect, useRef, useState } from 'react'
import { PageHeading } from '../../components/ui'
import { ApiRequestError, errorMessage } from '../../lib/api'
import { useAuth } from '../auth/auth'
import { SourceCitations } from '../knowledge/SourceCitations'
import type { Citation } from '../knowledge/SourceCitations'

type RunInput = { action: 'retrieve' | 'answer'; query: string }
type RunResult = {
  request_id: string
  steps: number
  latency_ms: number
  events?: Array<{ source: string; tool: string; outcome: string; duration_ms: number }>
  result: { action: 'retrieve'; data: { results: Array<Citation & { excerpt: string }> } } |
    { action: 'answer'; data: { status: 'answered' | 'insufficient_evidence'; answer: string; citations: Citation[] } }
}
type RunState = { kind: 'idle' | 'pending' | 'cancelled' } |
  { kind: 'error'; message: string } | { kind: 'complete'; response: RunResult }

const duration = (value: number) => (value / 1000).toFixed(2) + ' s'

export function WorkflowsPage() {
  const { request } = useAuth()
  const [action, setAction] = useState<RunInput['action']>('retrieve')
  const [query, setQuery] = useState('')
  const [state, setState] = useState<RunState>({ kind: 'idle' })
  const active = useRef<AbortController | null>(null)
  const last = useRef<RunInput | null>(null)
  useEffect(() => () => { active.current?.abort(); active.current = null }, [])
  const pending = state.kind === 'pending'

  function run(input: RunInput) {
    if (active.current || !input.query) return
    const controller = new AbortController()
    active.current = controller
    last.current = input
    setState({ kind: 'pending' })
    void request<RunResult>('/agents/run', {
      method: 'POST', json: input, signal: controller.signal, timeoutMs: 215_000,
    }).then((response) => {
      if (active.current === controller) setState({ kind: 'complete', response })
    }, (error: unknown) => {
      if (active.current !== controller) return
      const timedOut = (error instanceof Error && error.name === 'TimeoutError') ||
        (error instanceof ApiRequestError && error.status === 504)
      setState({ kind: 'error', message: timedOut ? 'The workflow timed out.' :
        errorMessage(error, 'The workflow request failed. Try again.') })
    }).finally(() => { if (active.current === controller) active.current = null })
  }

  function cancel() {
    const controller = active.current
    if (!controller) return
    active.current = null
    controller.abort()
    setState({ kind: 'cancelled' })
  }

  return <>
    <PageHeading title="AI Workflows" description="Run a read-only workflow against documents you can access." />
    <section className="panel management-card" aria-labelledby="workflow-heading">
      <div className="panel-heading"><h2 id="workflow-heading">Run workflow</h2></div>
      <form className="identity-form" onSubmit={(event) => { event.preventDefault(); run({ action, query: query.trim() }) }}>
        <label>Action<select value={action} disabled={pending} onChange={(event) => {
          setAction(event.target.value === 'answer' ? 'answer' : 'retrieve')
        }}>
          <option value="retrieve">Retrieve sources</option><option value="answer">Generate grounded answer</option>
        </select></label>
        <label>Query<textarea value={query} onChange={(event) => setQuery(event.target.value)}
          required maxLength={500} rows={3} disabled={pending} /></label>
        <div className="identity-action-row">
          <button type="submit" className="button button--primary" disabled={pending || !query.trim()}>Run agent</button>
          {pending && <button type="button" className="button button--secondary" onClick={cancel}>Cancel</button>}
        </div>
      </form>
      {pending && <p role="status">Waiting for the server to complete the workflow…</p>}
      {state.kind === 'cancelled' && <p role="status">Request cancelled in this browser.</p>}
      {state.kind === 'error' && <p role="alert" className="form-error">{state.message}</p>}
      {(state.kind === 'error' || state.kind === 'cancelled') &&
        <button className="button button--secondary" type="button" onClick={() => { if (last.current) run(last.current) }}>Retry</button>}
    </section>
    {state.kind === 'complete' && <WorkflowResult run={state.response} />}
  </>
}

function WorkflowResult({ run }: { run: RunResult }) {
  return <section className="panel management-card" aria-labelledby="workflow-result-heading">
    <div className="panel-heading"><h2 id="workflow-result-heading">Workflow result</h2></div>
    <p role="status">Completed · {run.steps} steps · {duration(run.latency_ms)}</p>
    <p>Request <code>{run.request_id}</code></p>
    {!!run.events?.length && <section aria-labelledby="workflow-events-heading">
      <h3 id="workflow-events-heading">Execution events</h3>
      <ul className="assistant-history">{run.events.map((event, index) => <li key={index}>
        {event.source === 'mcp' ? 'MCP' : 'Graph'} · {event.tool} · {event.outcome} · {duration(event.duration_ms)}
      </li>)}</ul>
    </section>}
    {run.result.action === 'answer' ? <>
      <h3>{run.result.data.status === 'answered' ? 'Grounded answer' : 'Insufficient evidence'}</h3>
      <p className="assistant-answer">{run.result.data.answer}</p>
      <SourceCitations citations={run.result.data.citations} />
    </> : <>
      <h3>Retrieved sources</h3>
      {!run.result.data.results.length && <p>No accessible sources matched.</p>}
      <ul className="assistant-history">{run.result.data.results.map((hit) => <li key={hit.chunk_id + ':' + hit.start_offset}>
        <SourceCitations citations={[hit]} />
        <p className="assistant-answer">{hit.excerpt}</p>
      </li>)}</ul>
    </>}
  </section>
}
