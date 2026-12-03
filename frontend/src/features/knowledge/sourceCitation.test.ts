import { describe, expect, it } from 'vitest'
import { parseCitation, splitCitation } from './sourceCitation'

describe('citation locations', () => {
  it('highlights the Unicode code point range returned by the API', () => {
    expect(splitCitation('😀 a quoted passage', 4, 10)).toEqual(['😀 a ', 'quoted', ' passage'])
    expect(splitCitation('😀', 0, 2)).toBeUndefined()
  })

  it('accepts only an exact chunk ID and a valid forward range', () => {
    const chunk = '7efe3dfe-c69d-4fb1-ac2f-1284ce5baace'
    expect(parseCitation(new URLSearchParams({ chunk, start: '0', end: '5' }))).toEqual({ chunkId: chunk, start: 0, end: 5 })
    expect(parseCitation(new URLSearchParams({ chunk, start: '5', end: '2' }))).toBeUndefined()
    expect(parseCitation(new URLSearchParams({ chunk: '../download', start: '0', end: '5' }))).toBeUndefined()
  })
})
