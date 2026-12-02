import type { ReactNode } from 'react'
import type { Page } from './useResource'

export function ResourceStatus({ error, retry }: { error?: string; retry: () => void }) {
  if (!error) return <p className="panel-copy" role="status">Loading…</p>
  return <div className="panel-copy"><p className="form-error" role="alert">{error}</p>
    <button type="button" className="button button--secondary" onClick={retry}>Try again</button>
  </div>
}

export function DataTable({ title, columns, children }: { title: string; columns: string[]; children: ReactNode }) {
  return (
    <div className="data-scroll" role="region" aria-label={title} tabIndex={0}>
      <table className="data-table">
        <caption className="sr-only">{title}</caption>
        <thead><tr>{columns.map((column) => <th key={column} scope="col">{column}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

export function Pagination({ page, change }: { page: Page<unknown>; change: (offset: number) => void }) {
  if (!page.total && !page.offset) return null
  return (
    <nav aria-label="Pagination" className="data-pagination">
      <p>{page.items.length ? page.offset + 1 : 0}–{page.offset + page.items.length} of {page.total}</p>
      <div>
        <button type="button" className="button button--secondary" disabled={page.offset === 0}
          onClick={() => change(Math.max(0, page.offset - page.limit))}>Previous</button>
        <button type="button" className="button button--secondary" disabled={page.offset + page.limit >= page.total}
          onClick={() => change(page.offset + page.limit)}>Next</button>
      </div>
    </nav>
  )
}
