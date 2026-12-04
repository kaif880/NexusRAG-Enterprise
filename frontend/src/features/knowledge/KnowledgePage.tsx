import { useState } from 'react'
import type { FormEvent } from 'react'
import { Files } from 'lucide-react'
import { useSearchParams } from 'react-router'
import { EmptyState, PageHeading } from '../../components/ui'
import { useAuth } from '../auth/auth'
import { DataTable, Pagination, ResourceStatus } from '../identity/IdentityUi'
import type { Department } from '../identity/models'
import { useOperation, usePolling, useResource } from '../identity/useResource'
import type { Page } from '../identity/useResource'
import { DocumentDrawer } from './DocumentDrawer'
import { parseCitation } from './sourceCitation'
import { jobLabels, visibilityLabels } from './documents'
import type { Collection, DocumentRecord, Scope, UploadLimits } from './documents'
import { ScopeFields, UploadForm } from './UploadForm'
import type { ScopeOptions } from './UploadForm'

function CollectionEditor({ options, editing, onSaved }: {
  options: ScopeOptions; editing: Collection | null; onSaved: () => void
}) {
  const { request } = useAuth()
  const [scope, setScope] = useState<Scope>({ visibility: options.isAdmin ? 'organization' : 'private', department_id: null })
  const { busy, error, run } = useOperation()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const description = data.get('description')
    const name = data.get('name')
    void run(async () => {
      await request(editing ? '/collections/' + editing.id : '/collections', {
        method: editing ? 'PATCH' : 'POST',
        json: { name, description, ...(editing ? {} : scope) },
      })
      form.reset()
      onSaved()
    })
  }
  return <form className="identity-form" onSubmit={submit}>
    <label>Collection name<input name="name" required maxLength={100} defaultValue={editing?.name} /></label>
    <label>Description<input name="description" maxLength={500} defaultValue={editing?.description} /></label>
    {!editing && <ScopeFields value={scope} onChange={setScope} options={options} />}
    {error && <p className="form-error" role="alert">{error}</p>}
    <button type="submit" className="button button--secondary" disabled={busy}>
      {editing ? 'Save collection' : 'Create collection'}
    </button>
  </form>
}

export function KnowledgePage() {
  const { state } = useAuth()
  const profile = state.kind === 'authenticated' ? state.user : null
  const canUpload = !!profile?.permissions.includes('documents:manage')
  const isAdmin = !!profile?.permissions.includes('documents:permissions')
  const departments = useResource<Page<Department>>(isAdmin ? '/departments?limit=100' : null)
  const options = { isAdmin, ownDepartment: profile?.department_id ?? null, departments: departments.data?.items ?? [] }
  const limits = useResource<UploadLimits>(canUpload ? '/documents/limits' : null)
  const collections = useResource<Page<Collection>>('/collections?limit=100', true)
  const [scope, setScope] = useState<Scope>({ visibility: isAdmin ? 'organization' : 'private', department_id: null })
  const [uploadCollection, setUploadCollection] = useState('')
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [location, setLocation] = useSearchParams()
  const selected = location.get('document')
  const linkedVersion = location.get('version') ?? ''
  const citation = linkedVersion ? parseCitation(location) : undefined
  function setSelected(documentId?: string) {
    const next = new URLSearchParams(location)
    if (documentId) next.set('document', documentId)
    else next.delete('document')
    next.delete('version')
    for (const parameter of ['chunk', 'start', 'end']) next.delete(parameter)
    setLocation(next, { replace: true })
  }
  const [editing, setEditing] = useState<Collection | null>(null)
  const [notice, setNotice] = useState('')
  const path = '/documents?limit=20&offset=' + offset + (query ? '&' + query : '')
  const documents = useResource<Page<DocumentRecord>>(path, true)
  const inProgress = documents.data?.items.some((item) => ['pending', 'processing'].includes(item.latest.processing.state)) ?? false
  usePolling(inProgress, documents.reload, documents.loading)
  const uploadQuery = new URLSearchParams({ collection_id: uploadCollection, visibility: scope.visibility })
  if (scope.department_id) uploadQuery.set('department_id', scope.department_id)

  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const filters = new URLSearchParams()
    for (const [key, value] of new FormData(event.currentTarget)) if (typeof value === 'string' && value) filters.set(key, value)
    setQuery(filters.toString())
    setOffset(0)
  }

  return <>
    <PageHeading title="Knowledge Base" description="Upload source documents, follow processing, and inspect published versions." />
    {notice && <p className="form-notice management-notice" role="status">{notice}</p>}
    <div className={canUpload ? 'management-layout document-layout' : 'document-layout'}>
      <div className="management-aside">
        <section className="panel management-card" aria-labelledby="document-list-heading">
          <div className="panel-heading"><h2 id="document-list-heading">Document collection</h2></div>
          <form className="document-filter" onSubmit={filter} aria-label="Document filters">
            <label>Search documents<input name="q" type="search" maxLength={120} placeholder="Title or filename" /></label>
            <label>Collection<select name="collection_id"><option value="">All collections</option>
              {collections.data?.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select></label>
            <label>Processing<select name="state"><option value="">All states</option>
              <option value="pending">Pending</option><option value="processing">Processing</option>
              <option value="ready">Ready</option><option value="failed">Failed</option>
            </select></label>
            <label>Visibility<select name="visibility"><option value="">All visibility</option>
              {Object.entries(visibilityLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select></label>
            <label>Archive<select name="archived"><option value="">Active documents</option><option value="true">Archived</option></select></label>
            <button type="submit" className="button button--secondary">Apply filters</button>
          </form>
          {documents.error || !documents.data ? <ResourceStatus error={documents.error} retry={documents.reload} /> : <>
            {documents.data.items.length ? <DataTable title="Documents" columns={['Document', 'Visibility', 'Latest processing', 'Details']}>
              {documents.data.items.map((item) => <tr key={item.id}>
                <td><strong>{item.title}</strong><small>Version {item.latest.number} · {item.latest.format.toUpperCase()}</small></td>
                <td>{visibilityLabels[item.visibility]}</td>
                <td><span className="record-status" data-state={item.latest.processing.state === 'ready' ? 'success' :
                  item.latest.processing.state === 'failed' ? 'failure' : 'pending'}>
                  {jobLabels[item.latest.processing.stage]}</span>
                  {item.current_version_id && item.current_version_id !== item.latest.id && <small>Previous version published</small>}
                </td>
                <td><button type="button" className="button button--secondary" aria-label={'Details for ' + item.title}
                  onClick={() => setSelected(item.id)}>Details</button></td>
              </tr>)}
            </DataTable> : <EmptyState icon={Files} title="No documents available" description={canUpload
              ? 'Upload a file or adjust the filters to find documents you can access.'
              : 'Adjust the filters to find documents you can access.'} />}
            <Pagination page={documents.data} change={setOffset} />
          </>}
        </section>

        {canUpload && <section className="panel management-card" aria-labelledby="collections-heading">
          <div className="panel-heading audit-heading">
            <h2 id="collections-heading">{editing ? 'Edit collection' : 'Create collection'}</h2>
            {editing && <button type="button" className="button button--secondary" onClick={() => setEditing(null)}>Cancel</button>}
          </div>
          <CollectionEditor key={editing?.id ?? 'new'} options={options} editing={editing} onSaved={() => {
            setEditing(null); collections.reload(); setNotice('Collection saved.')
          }} />
          <ul className="collection-directory" aria-label="Writable collections">
            {collections.data?.items.filter((item) => item.can_manage).map((item) => (
              <li key={item.id}><span>{item.name}</span><button type="button" className="button button--secondary"
                aria-label={'Edit collection ' + item.name} onClick={() => setEditing(item)}>Edit</button></li>
            ))}
          </ul>
        </section>}
      </div>
      {canUpload && <section className="panel management-card" aria-labelledby="upload-documents-heading">
        <div className="panel-heading"><h2 id="upload-documents-heading">Upload documents</h2></div>
        {limits.data && collections.data ? <UploadForm path={'/documents?' + uploadQuery} limits={limits.data}
          disabled={!uploadCollection || (scope.visibility === 'department' && !scope.department_id)} onUploaded={() => {
            setNotice('Upload accepted. The ingestion worker will process the files.'); documents.reload()
          }}>
          <label>Upload collection<select required value={uploadCollection}
            onChange={(event) => setUploadCollection(event.target.value)}>
            <option value="">Choose collection</option>
            {collections.data.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></label>
          {!collections.data.items.length && <p className="form-help">Create a collection to start uploading.</p>}
          <ScopeFields value={scope} onChange={setScope} options={options} />
        </UploadForm> : <ResourceStatus error={limits.error || collections.error}
          retry={() => { limits.reload(); collections.reload() }} />}
      </section>}
    </div>
    {selected && <DocumentDrawer key={location.toString()} documentId={selected} initialVersion={linkedVersion} citation={citation} settings={limits.data} options={options}
      close={() => setSelected(undefined)} changed={() => documents.reload()} />}
  </>
}
