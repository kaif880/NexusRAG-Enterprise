export interface SourceCitation {
  chunkId: string
  start: number
  end: number
}

export function parseCitation(parameters: URLSearchParams): SourceCitation | undefined {
  const chunkId = parameters.get('chunk')
  const start = parameters.get('start')
  const end = parameters.get('end')
  if (!chunkId || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(chunkId) ||
    !start || !end || !/^\d{1,6}$/.test(start) || !/^\d{1,6}$/.test(end) || Number(start) >= Number(end)) return
  return { chunkId, start: Number(start), end: Number(end) }
}

export function splitCitation(text: string, start: number, end: number) {
  // PostgreSQL and Python offsets count Unicode code points.
  const characters = Array.from(text)
  if (end > characters.length) return
  return [characters.slice(0, start).join(''), characters.slice(start, end).join(''), characters.slice(end).join('')]
}
