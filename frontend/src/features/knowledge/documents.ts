export type Visibility = 'organization' | 'department' | 'private'
export type ProcessingState = 'pending' | 'processing' | 'ready' | 'failed'

export interface Scope {
  visibility: Visibility
  department_id: string | null
}

export interface Collection extends Scope {
  id: string
  name: string
  description: string
  can_manage: boolean
}

export interface Job {
  state: ProcessingState
  stage: string
  attempts: number
  error_code: string | null
}

export interface Version {
  id: string
  number: number
  filename: string
  format: string
  checksum: string
  size_bytes: number
  uploader: string
  created_at: string
  processing: Job
}

export interface DocumentRecord extends Scope {
  id: string
  title: string
  collection_id: string
  current_version_id: string | null
  archived_at: string | null
  latest: Version
  can_manage: boolean
}

export interface UploadLimits {
  max_file_bytes: number
  max_files: number
  formats: string[]
}

export interface DocumentStats {
  documents: number
  ready: number
  processing: number
  failed: number
}

export interface Preview {
  text: string
  truncated: boolean
}

export interface DocumentChunk {
  id: string
  position: number
  text: string
  source: { locations: Array<Record<string, string | number>>; start: number; end: number }
}

export const visibilityLabels: Record<Visibility, string> = {
  organization: 'Organization-wide', department: 'Department', private: 'Private',
}

export const jobLabels: Record<string, string> = {
  queued: 'Pending', extracting: 'Extracting', publishing: 'Publishing', complete: 'Ready', failed: 'Failed',
}

export const failureMessages: Record<string, string> = {
  empty_document: 'The file contains no meaningful text.',
  corrupt_document: 'The file is damaged or uses an unsupported structure.',
  invalid_encoding: 'Save text files as UTF-8 or as UTF-16 with a byte-order mark.',
  malformed_csv: 'Check the CSV quoting and use the same number of columns on each row.',
  encrypted_pdf: 'Upload a PDF copy without password protection.',
  ocr_required: 'This scanned PDF needs OCR before it can be ingested.',
  archive_limit: 'The DOCX package exceeds the expansion limit.',
  unsafe_archive: 'The DOCX package contains an unsafe member.',
  invalid_docx: 'Upload a valid macro-free DOCX file.',
  extraction_limit: 'The extraction exceeds the document or parser limits.',
  processing_timeout: 'The parser reached its time limit.',
  parser_unavailable: 'The parser is temporarily unavailable.',
  original_unavailable: 'The original file is unavailable.',
  original_changed: 'The stored original failed its integrity check.',
  attempt_limit: 'The job reached its retry limit after interruptions.',
}

export function validateFiles(files: File[], limits: UploadLimits, maximum = limits.max_files) {
  if (!files.length) return 'Choose one or more files.'
  if (files.length > maximum) return `Select up to ${maximum} file(s) per upload.`
  for (const file of files) {
    if (!limits.formats.includes(file.name.match(/\.([^.]+)$/)?.[1].toLowerCase() ?? '')) {
      return 'Choose PDF, DOCX, TXT, CSV, or Markdown files.'
    }
    if (file.size === 0) return 'Remove empty files before uploading.'
    if (file.size > limits.max_file_bytes) return 'A file exceeds the per-file upload limit.'
  }
  return ''
}
