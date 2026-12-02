import { CloudUpload, FileText, Files, Search } from 'lucide-react'
import { EmptyState, IconTile, PageHeading, PreviewNotice } from '../../components/ui'

export function KnowledgePage() {
  return (
    <>
      <PageHeading title="Knowledge Base" description="Organize source documents and track their processing across the workspace." preview />
      <PreviewNotice title="Document services unavailable">
        Uploads, collection search, and processing status require the future ingestion service.
      </PreviewNotice>

      <div className="knowledge-layout">
        <section className="panel document-collection" aria-labelledby="collection-heading">
          <div className="panel-heading"><Files size={18} aria-hidden="true" /><h2 id="collection-heading">Document collection</h2></div>
          <div className="collection-toolbar" aria-describedby="collection-note">
            <label className="collection-search">
              <span className="sr-only">Search documents</span>
              <Search size={16} aria-hidden="true" />
              <input disabled placeholder="Search documents" />
            </label>
            <label className="collection-filter">
              <span className="sr-only">Filter by processing status</span>
              <select disabled><option>All statuses</option></select>
            </label>
          </div>
          <p className="sr-only" id="collection-note">Search and filters are unavailable until ingestion is connected.</p>
          <table className="collection-table">
            <caption className="sr-only">Documents with metadata and processing status</caption>
            <thead>
              <tr>{['Document', 'Format', 'Last updated', 'Processing'].map((column) =>
                <th scope="col" key={column}>{column}</th>)}</tr>
            </thead>
            <tbody>
              <tr><td colSpan={4}><EmptyState icon={Files} title="No document collection available"
                description="Documents and processing status will appear here once ingestion is connected." /></td></tr>
            </tbody>
          </table>
        </section>

        <div className="knowledge-layout__aside">
          <section className="panel upload-panel" aria-labelledby="upload-heading">
            <div className="panel-heading"><CloudUpload size={18} aria-hidden="true" /><h2 id="upload-heading">Upload documents</h2></div>
            <div className="upload-panel__drop">
              <IconTile icon={CloudUpload} accent="neutral" />
              <p id="upload-note">File uploads are unavailable during this preview.</p>
              <button type="button" className="button button--primary" disabled aria-describedby="upload-note">Choose files</button>
            </div>
          </section>

          <section className="panel" aria-labelledby="document-details-heading">
            <div className="panel-heading"><FileText size={18} aria-hidden="true" /><h2 id="document-details-heading">Document details</h2></div>
            <div className="panel-copy"><h3>No document selected</h3><p>Select a document when the collection is available to view its metadata and processing history.</p></div>
          </section>
        </div>
      </div>
    </>
  )
}
