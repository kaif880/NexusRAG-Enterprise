import { useEffect, useRef, useState } from 'react'
import { ArrowUpLeft, BookOpen, History, MessageSquareText, Send } from 'lucide-react'
import { Link } from 'react-router'
import { EmptyState, PageHeading } from '../../components/ui'
import { ApiRequestError, errorMessage } from '../../lib/api'
import { useAuth } from '../auth/auth'
import type { DocumentChunk } from '../knowledge/documents'

interface Citation {
  document_id: string
  version_id: string
  chunk_id: string
  title: string
  start_offset: number
  end_offset: number
  source: DocumentChunk['source']
}

interface Answer {
  status: 'answered' | 'insufficient_evidence'
  answer: string
  citations: Citation[]
  timing: { retrieval_ms: number; model_ms: number | null; total_ms: number }
}

type Turn = { id: number; question: string } & (
  { kind: 'waiting' | 'cancelled' } |
  { kind: 'failed'; reason: string } |
  { kind: 'complete'; answer: Answer }
)

const examples = [
  'Where can I find the incident escalation policy?',
  'What changed in the latest onboarding guide?',
  'Which runbook covers an application outage?',
]

function citationUrl(citation: Citation) {
  return '/knowledge-base?' + new URLSearchParams({
    document: citation.document_id, version: citation.version_id, chunk: citation.chunk_id,
    start: String(citation.start_offset), end: String(citation.end_offset),
  })
}

function Citations({ citations }: { citations: Citation[] }) {
  return <ol className="assistant-citations">
    {citations.map((citation) => <li key={citation.chunk_id + ':' + citation.start_offset}>
      <Link to={citationUrl(citation)} target="_blank" rel="noopener">{citation.title}</Link>
      <small>{citation.source.locations.map((location) =>
        Object.entries(location).map(([field, value]) => field + ' ' + value).join(' · ')).join(' / ')}</small>
    </li>)}
  </ol>
}

function seconds(milliseconds: number) {
  return (milliseconds / 1000).toFixed(2) + ' s'
}

export function AssistantPage() {
  const { request } = useAuth()
  const [draft, setDraft] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const active = useRef<{ turn: number; controller: AbortController } | null>(null)
  const nextId = useRef(0)
  const composer = useRef<HTMLTextAreaElement>(null)
  useEffect(() => () => { active.current?.controller.abort(); active.current = null }, [])
  const pending = turns.some((turn) => turn.kind === 'waiting')
  const latest = [...turns].reverse().find((turn) => turn.kind === 'complete' && turn.answer.citations.length)

  function update(turn: Turn) {
    setTurns((current) => current.map((item) => item.id === turn.id ? turn : item))
  }

  function send(question: string, existingId?: number) {
    if (!question || active.current) return
    const id = existingId ?? ++nextId.current
    const controller = new AbortController()
    const flight = { turn: id, controller }
    active.current = flight
    const turn: Turn = { id, question, kind: 'waiting' }
    if (existingId === undefined) {
      setTurns((current) => [...current, turn])
      setDraft('')
    } else update(turn)

    void request<Answer>('/answers', {
      method: 'POST', json: { question }, signal: controller.signal, timeoutMs: 200_000,
    }).then((answer) => {
      if (active.current === flight) update({ id, question, kind: 'complete', answer })
    }, (error: unknown) => {
      if (active.current !== flight) return
      const timeout = (error instanceof Error && error.name === 'TimeoutError') ||
        (error instanceof ApiRequestError && error.status === 504)
      update({ id, question, kind: 'failed', reason: timeout ? 'Answer generation timed out.' :
        errorMessage(error, 'The answer request failed. Check the connection and try again.') })
    }).finally(() => {
      if (active.current === flight) active.current = null
    })
  }

  function cancel() {
    const flight = active.current
    const turn = turns.find((item) => item.id === flight?.turn)
    if (!flight || !turn) return
    active.current = null
    flight.controller.abort()
    update({ id: turn.id, question: turn.question, kind: 'cancelled' })
  }

  return <>
    <PageHeading title="AI Assistant" description="Ask questions about enterprise knowledge and review the sources behind each answer." />
    <div className="assistant-layout">
      <section className="panel conversation" aria-labelledby="conversation-heading">
        <div className="panel-heading"><MessageSquareText size={18} aria-hidden="true" /><h2 id="conversation-heading">Conversation</h2></div>
        <div className="conversation__body">
          {!turns.length ? <>
            <EmptyState icon={MessageSquareText} title="No messages yet" description="Ask a question about documents you can access." />
            <div className="example-questions" aria-labelledby="example-questions-heading">
              <h3 id="example-questions-heading">Example questions</h3>
              {examples.map((example) => <button className="example-question" type="button" key={example} onClick={() => {
                setDraft(example)
                composer.current?.focus()
              }}><span>{example}</span><ArrowUpLeft size={15} aria-hidden="true" /></button>)}
            </div>
          </> : <ol className="assistant-turns" aria-label="Conversation messages">
            {turns.map((turn) => <li key={turn.id} id={'question-' + turn.id}>
              <div className="assistant-question"><strong>You</strong><p>{turn.question}</p></div>
              <div className="assistant-reply">
                {turn.kind === 'waiting' && <p role="status">Generating an answer…</p>}
                {turn.kind === 'complete' && <>
                  <strong>{turn.answer.status === 'answered' ? 'Assistant' : 'Insufficient evidence'}</strong>
                  <p className="assistant-answer" role="status">{turn.answer.answer}</p>
                  {turn.answer.citations.length > 0 && <Citations citations={turn.answer.citations} />}
                  <small className="assistant-timing">
                    Retrieval {seconds(turn.answer.timing.retrieval_ms)}
                    {turn.answer.timing.model_ms !== null && ' · Model ' + seconds(turn.answer.timing.model_ms)}
                    {' · Total ' + seconds(turn.answer.timing.total_ms)}
                  </small>
                </>}
                {(turn.kind === 'failed' || turn.kind === 'cancelled') && <>
                  <p role={turn.kind === 'failed' ? 'alert' : 'status'}>{turn.kind === 'failed' ? turn.reason : 'Answer generation cancelled.'}</p>
                  <button type="button" className="button button--secondary" disabled={pending}
                    onClick={() => send(turn.question, turn.id)}>Retry</button>
                </>}
              </div>
            </li>)}
          </ol>}
        </div>
        <form className="composer" onSubmit={(event) => { event.preventDefault(); send(draft.trim()) }}>
          <label htmlFor="assistant-draft" className="sr-only">Message draft</label>
          <textarea id="assistant-draft" ref={composer} value={draft} maxLength={500} onChange={(event) => setDraft(event.target.value)}
            placeholder="Ask a question…" rows={2} aria-describedby="composer-note" />
          <div className="composer__footer">
            <p id="composer-note">This conversation is kept on this page only.</p>
            {pending ? <button type="button" className="button button--secondary" onClick={cancel}>Cancel</button> :
              <button type="submit" className="button button--primary" disabled={!draft.trim()}>
                <Send size={15} aria-hidden="true" />Send
              </button>}
          </div>
        </form>
      </section>
      <aside className="panel conversation-history" aria-labelledby="history-heading">
        <div className="panel-heading"><History size={18} aria-hidden="true" /><h2 id="history-heading">This conversation</h2></div>
        <div className="panel-copy">{turns.length ? <ol className="assistant-history">
          {turns.map((turn) => <li key={turn.id}><a href={'#question-' + turn.id}>{turn.question}</a></li>)}
        </ol> : <p>No questions yet.</p>}</div>
      </aside>
      <aside className="panel conversation-sources" aria-labelledby="sources-heading">
        <div className="panel-heading"><BookOpen size={17} aria-hidden="true" /><h2 id="sources-heading">Latest answer sources</h2></div>
        <div className="panel-copy">{latest?.kind === 'complete' ? <Citations citations={latest.answer.citations} /> : <p>No citations yet.</p>}</div>
      </aside>
    </div>
  </>
}
