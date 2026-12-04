import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Search } from 'lucide-react'
import { Link } from 'react-router'
import { EmptyState, PageHeading } from '../../components/ui'
import { useAuth } from '../auth/auth'
import { ResourceStatus } from '../identity/IdentityUi'
import { useOperation, useResource } from '../identity/useResource'
import type { Page } from '../identity/useResource'
import type { Collection, DocumentRecord } from '../knowledge/documents'
import type { Readiness, SearchHit, SearchResponse } from './models'
import './search.css'

const unavailable = {
  disabled: 'Semantic indexing is disabled. Keyword search is available.',
  database_unavailable: 'The semantic index is unavailable. Keyword search is available.',
  model_unavailable: 'The local embedding model is unavailable. Keyword search is available.',
}

type SearchMode = 'semantic' | 'hybrid' | 'keyword'

function Excerpt({ excerpt, query }: { excerpt: string; query: string }) {
  const match = excerpt.toLowerCase().indexOf(query.toLowerCase())
  if (match < 0 || excerpt.slice(match, match + query.length).toLowerCase() !== query.toLowerCase()) return <p>{excerpt}</p>
  return <p>{excerpt.slice(0, match)}<mark>{excerpt.slice(match, match + query.length)}</mark>{excerpt.slice(match + query.length)}</p>
}

function Result({ hit, query }: { hit: SearchHit; query: string }) {
  const target = '/knowledge-base?' + new URLSearchParams({ document: hit.document_id, version: hit.version_id })
  return <li className="panel semantic-result">
    <div className="semantic-result-heading">
      <div><h3><Link to={target}>{hit.title}</Link></h3><p>{hit.collection} · Version {hit.version_number} · Chunk {hit.chunk_position + 1}</p></div>
      {hit.similarity === undefined ? <span className="semantic-similarity">
        {hit.semantic_rank ? (hit.keyword_rank ? 'Keyword and semantic match' : 'Semantic match') : 'Keyword match'}
      </span> : <span className="semantic-similarity" title="Cosine similarity on a scale from −1 to 1">
        Similarity {hit.similarity.toFixed(3)}
      </span>}
    </div>
    <Excerpt excerpt={hit.excerpt} query={query} />
    <ul className="semantic-locations" aria-label="Source locations">
      {hit.source.locations.map((location, index) => <li key={index}>
        {Object.entries(location).map(([field, value]) => `${field} ${value}`).join(' · ')}
      </li>)}
    </ul>
    <Link to={target} className="button button--secondary">Open source preview</Link>
  </li>
}

export function SearchPage() {
  const { request } = useAuth()
  const readiness = useResource<Readiness>('/semantic/readiness', true)
  const collections = useResource<Page<Collection>>('/collections?limit=100')
  const [collection, setCollection] = useState('')
  const [documentId, setDocumentId] = useState('')
  const [documentName, setDocumentName] = useState('')
  const [documentQuery, setDocumentQuery] = useState('')
  const [selectedMode, setSelectedMode] = useState<SearchMode>('semantic')
  const [results, setResults] = useState<{ data: SearchResponse; query: string }>()
  const semanticAvailable = readiness.data?.state === 'available' || readiness.data?.state === 'loaded'
  const mode = semanticAvailable ? selectedMode : 'keyword'
  const titlePending = documentName.trim() !== documentQuery
  useEffect(() => {
    const timer = window.setTimeout(() => setDocumentQuery(documentName.trim()), 300)
    return () => window.clearTimeout(timer)
  }, [documentName])
  const path = titlePending ? null
    : '/documents?limit=100&q=' + encodeURIComponent(documentQuery) + (collection ? '&collection_id=' + collection : '')
  const documents = useResource<Page<DocumentRecord>>(path)
  const { busy, error, run } = useOperation()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const query = String(data.get('query') ?? '').trim()
    if (!query || busy) return
    setResults(undefined)
    void run(async () => {
      const response = await request<SearchResponse>(`/${mode}/search`, {
        method: 'POST', timeoutMs: 60_000,
        json: { query, top_k: Number(data.get('top_k')), collection_id: collection || null, document_id: documentId || null },
      })
      setResults({ data: response, query })
    })
  }

  return <div className="semantic-page">
    <PageHeading title="Intelligent Search" description="Find published documents by keyword and meaning, then open the matching source." />
    {readiness.error || !readiness.data ? <ResourceStatus error={readiness.error} retry={readiness.reload} /> :
      readiness.data.state in unavailable && <div className="panel semantic-status" role="status">
        <p>{unavailable[readiness.data.state as keyof typeof unavailable]}</p>
        <button type="button" className="button button--secondary" onClick={readiness.reload}>Check model status</button>
      </div>}
    <form className="panel semantic-form identity-form" aria-label="Document search" onSubmit={submit}>
      <label>Search query<textarea name="query" required maxLength={1200} rows={3}
        placeholder="How can a locked-out employee reset their password?" disabled={busy} /></label>
      <div className="semantic-filters">
        <label>Search mode<select value={mode} disabled={busy} onChange={(event) => {
          setSelectedMode(event.target.value as SearchMode); setResults(undefined)
        }}>
          <option value="semantic" disabled={!semanticAvailable}>Semantic</option>
          <option value="hybrid" disabled={!semanticAvailable}>Hybrid</option>
          <option value="keyword">Keyword</option>
        </select></label>
        <label>Collection<select value={collection} disabled={busy} onChange={(event) => {
          setCollection(event.target.value); setDocumentId('')
        }}><option value="">All collections</option>{collections.data?.items.map((item) =>
          <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label>Find document by title<input value={documentName} type="search" maxLength={120} disabled={busy}
          onChange={(event) => { setDocumentId(''); setDocumentName(event.target.value) }} /></label>
        <label>Document<select value={documentId} disabled={busy || !documents.data}
          onChange={(event) => setDocumentId(event.target.value)}>
          <option value="">All documents</option>{documents.data?.items.filter((item) => item.current_version_id).map((item) =>
            <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
        <label>Results<select name="top_k" defaultValue="5" disabled={busy}>
          {[1, 3, 5, 10, 20].filter((count) => count <= (readiness.data?.max_top_k ?? 5)).map((count) =>
            <option key={count} value={count}>{count}</option>)}
        </select></label>
      </div>
      {(collections.error || documents.error) && <ResourceStatus error={collections.error || documents.error}
        retry={() => { if (collections.error) collections.reload(); if (documents.error) documents.reload() }} />}
      <button className="button button--primary" type="submit" disabled={busy}><Search size={16} aria-hidden="true" />Search passages</button>
    </form>
    {busy && <p className="semantic-status" role="status">Searching indexed passages…</p>}
    {error && <p className="form-error semantic-status" role="alert">{error}</p>}
    {results && (results.data.results.length ? <section aria-labelledby="semantic-results">
      <div className="section-heading"><h2 id="semantic-results">Ranked passages</h2>
        <p role="status">{results.data.results.length} passages · {results.data.latency_ms.toLocaleString()} ms</p></div>
      <ol className="semantic-results">{results.data.results.map((hit) => <Result query={results.query} hit={hit} key={hit.passage_id ?? hit.version_id} />)}</ol>
    </section> : <div className="panel semantic-status"><EmptyState icon={Search} title="No matching passages found"
      description="Try another collection or remove a document filter." /></div>)}
  </div>
}
