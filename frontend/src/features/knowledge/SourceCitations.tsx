import { Link } from 'react-router'
import type { DocumentChunk } from './documents'

export interface Citation {
  document_id: string
  version_id: string
  chunk_id: string
  title: string
  start_offset: number
  end_offset: number
  source: DocumentChunk['source']
}

export function SourceCitations({ citations }: { citations: Citation[] }) {
  return <ol className="assistant-citations">
    {citations.map((citation) => {
      const target = '/knowledge-base?' + new URLSearchParams({
        document: citation.document_id, version: citation.version_id, chunk: citation.chunk_id,
        start: String(citation.start_offset), end: String(citation.end_offset),
      })
      return <li key={citation.chunk_id + ':' + citation.start_offset + ':' + citation.end_offset}>
        <Link to={target} target="_blank" rel="noopener">{citation.title}</Link>
        <small>{citation.source.locations.map((location) =>
          Object.entries(location).map(([field, value]) => field + ' ' + value).join(' · ')).join(' / ')}</small>
      </li>
    })}
  </ol>
}
