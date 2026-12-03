import type { DocumentChunk } from '../knowledge/documents'

export interface IndexingStatus {
  version_id: string | null
  state: 'disabled' | 'awaiting_ingestion' | 'pending' | 'processing' | 'ready' | 'failed'
  attempts: number
  max_attempts: number
  passage_count: number
  error_code: string | null
  can_retry: boolean
}

export interface IndexingStats {
  enabled: boolean
  ready: number
  pending: number
  processing: number
  failed: number
}

export interface Readiness {
  state: 'disabled' | 'database_unavailable' | 'model_unavailable' | 'available' | 'loaded'
  max_top_k: number
}

export interface SearchHit {
  passage_id?: string
  document_id: string
  title: string
  collection: string
  version_id: string
  version_number: number
  chunk_position: number
  excerpt: string
  keyword_rank?: number | null
  semantic_rank?: number | null
  rrf_score?: number | null
  similarity?: number
  source: DocumentChunk['source']
}

export interface SearchResponse {
  results: SearchHit[]
  latency_ms: number
}
