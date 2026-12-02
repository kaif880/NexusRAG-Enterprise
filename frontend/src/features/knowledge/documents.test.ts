import { describe, expect, it } from 'vitest'
import { validateFiles } from './documents'

const limits = { max_file_bytes: 5, max_files: 2, formats: ['md', 'txt'] }

describe('upload file selection', () => {
  it('accepts files with supported extensions and bounded byte counts', () => {
    expect(validateFiles([new File(['café'], 'Notes.MD')], limits)).toBe('')
  })

  it('reports unsupported, oversized, and empty files before upload', () => {
    expect(validateFiles([new File(['x'], 'txt')], limits)).toContain('Choose PDF')
    expect(validateFiles([new File(['123456'], 'notes.txt')], limits)).toContain('per-file')
    expect(validateFiles([new File([], 'notes.txt')], limits)).toContain('empty')
  })

  it('limits batch size and replacement selection', () => {
    const file = new File(['x'], 'notes.txt')
    expect(validateFiles([file, file, file], limits)).toContain('up to 2')
    expect(validateFiles([file, file], limits, 1)).toContain('up to 1')
  })
})
