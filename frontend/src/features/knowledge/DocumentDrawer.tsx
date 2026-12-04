import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { Modal } from '../../components/Modal'
import { IconButton } from '../../components/ui'
import { useAuth } from '../auth/auth'
import { Pagination, ResourceStatus } from '../identity/IdentityUi'
import type { UserRecord } from '../identity/models'
import { useOperation, usePolling, useResource } from '../identity/useResource'
import type { Page } from '../identity/useResource'
import type { IndexingStatus } from '../search/models'
import { failureMessages, jobLabels, visibilityLabels } from './documents'
import type { DocumentChunk, DocumentRecord, Preview, Scope, UploadLimits, Version } from './documents'
import { ScopeFields, UploadForm } from './UploadForm'
import type { ScopeOptions } from './UploadForm'
import { splitCitation } from './sourceCitation'
import type { SourceCitation } from './sourceCitation'

interface PermissionBody extends Scope { read_user_ids: string[] }

function PermissionsForm({ path, options, initial, changed }: {
  path: string; options: ScopeOptions; initial: PermissionBody; changed: () => void
}) {
  const { request } = useAuth()
  const [scope, setScope] = useState<Scope>(initial)
  const [grants, setGrants] = useState(initial.read_user_ids)
  const [search, setSearch] = useState('')
  const users = useResource<Page<UserRecord>>(scope.visibility === 'private' ? '/users?limit=20&q=' + encodeURIComponent(search) : null)
  const { busy, error, run } = useOperation()
  return <form className="identity-form" onSubmit={(event) => {
    event.preventDefault()
    void run(async () => {
      await request(path, {
        method: 'PUT', json: { ...scope, read_user_ids: scope.visibility === 'private' ? grants : [] },
      })
      if (scope.visibility !== 'private') setGrants([])
      changed()
    })
  }}>
    <ScopeFields value={scope} onChange={setScope} options={options} />
    {scope.visibility === 'private' && <fieldset className="role-options document-grants">
      <legend>Explicit read access · {grants.length} selected</legend>
      <label>Find active users<input type="search" maxLength={100} value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      {users.error || !users.data ? <ResourceStatus error={users.error} retry={users.reload} /> :
        users.data.items.filter((account) => account.is_active).map((account) => (
          <label key={account.id}><input type="checkbox" checked={grants.includes(account.id)}
            onChange={(event) => {
              const checked = event.target.checked
              setGrants((current) => checked ? [...current, account.id] : current.filter((id) => id !== account.id))
            }} />{account.display_name} · {account.email}</label>
        ))}
      {!!grants.length && <button type="button" className="button button--secondary" onClick={() => setGrants([])}>Clear all grants</button>}
    </fieldset>}
    {error && <p className="form-error" role="alert">{error}</p>}
    <button type="submit" className="button button--primary" disabled={busy}>Save permissions</button>
  </form>
}

function VersionContent({ path, version }: { path: string; version: Version }) {
  const { request } = useAuth()
  const [offset, setOffset] = useState(0)
  const [mode, setMode] = useState<'preview' | 'chunks'>('preview')
  const preview = useResource<Preview>(mode === 'preview' ? path + '/preview' : null)
  const chunks = useResource<Page<DocumentChunk>>(mode === 'chunks' ? path + '/chunks?limit=10&offset=' + offset : null)
  const { busy, error, run } = useOperation()

  function download() {
    void run(async () => {
      const blob = await request<Blob>(path + '/download', { responseType: 'blob' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = version.filename
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    })
  }

  return <section className="document-drawer-section" aria-labelledby="version-content-heading">
    <div className="document-section-header">
      <h3 id="version-content-heading">Version content</h3>
      <button type="button" className="button button--secondary" disabled={busy} onClick={download}>Download original</button>
    </div>
    {error && <p className="form-error" role="alert">{error}</p>}
    <div className="identity-action-row">
      <button type="button" aria-pressed={mode === 'preview'} className="button button--secondary"
        onClick={() => setMode('preview')}>Extracted text</button>
      <button type="button" aria-pressed={mode === 'chunks'} className="button button--secondary"
        onClick={() => setMode('chunks')}>Inspect chunks</button>
    </div>
    {mode === 'preview' && (preview.data && !preview.error ? <>
      <pre className="document-text">{preview.data.text}</pre>
      {preview.data.truncated && <p className="form-help">The preview is limited to the first 60,000 characters. Inspect chunks for the remaining text.</p>}
    </> : <ResourceStatus error={preview.error} retry={preview.reload} />)}
    {mode === 'chunks' && (chunks.data && !chunks.error ? <>
      <ol className="document-chunks">
        {chunks.data.items.map((chunk) => <li key={chunk.id}>
          <strong>Chunk {chunk.position + 1}</strong>
          <code>{chunk.id}</code>
          <ul aria-label="Source locations">{chunk.source.locations.map((location, index) =>
            <li key={index}>{Object.entries(location).map(([field, value]) => field + ' ' + value).join(' · ')}</li>)}</ul>
          <pre className="document-text">{chunk.text}</pre>
        </li>)}
      </ol>
      <Pagination page={chunks.data} change={setOffset} />
    </> : <ResourceStatus error={chunks.error} retry={chunks.reload} />)}
  </section>
}

function CitedSource({ path, citation }: { path: string; citation: SourceCitation }) {
  const chunk = useResource<DocumentChunk>(path + '/chunks/' + citation.chunkId)
  const highlighted = useRef<HTMLElement>(null)
  useEffect(() => { if (chunk.data) highlighted.current?.focus() }, [chunk.data])
  const parts = chunk.data && splitCitation(chunk.data.text, citation.start, citation.end)
  return <section className="document-drawer-section" aria-labelledby="cited-source-heading">
    <h3 id="cited-source-heading">Cited passage</h3>
    {chunk.error || !chunk.data ? <ResourceStatus error={chunk.error} retry={chunk.reload} /> : <>
      <p>Chunk {chunk.data.position + 1}</p>
      <ul aria-label="Source locations">{chunk.data.source.locations.map((location, index) =>
        <li key={index}>{Object.entries(location).map(([field, value]) => field + ' ' + value).join(' · ')}</li>)}</ul>
      {parts ? <pre className="document-text">{parts[0]}<mark ref={highlighted} tabIndex={-1}
        aria-label="Cited text">{parts[1]}</mark>{parts[2]}</pre> : <p role="status">The cited text range is unavailable.</p>}
    </>}
  </section>
}

export function DocumentDrawer({ documentId, initialVersion = '', citation, options, settings, close, changed }: {
  documentId: string; initialVersion?: string; citation?: SourceCitation; options: ScopeOptions; settings?: UploadLimits; close: () => void; changed: () => void
}) {
  const { request } = useAuth()
  const path = '/documents/' + documentId
  const [versionId, setVersionId] = useState(initialVersion)
  const [offset, setOffset] = useState(0)
  const [confirm, setConfirm] = useState(false)
  const [notice, setNotice] = useState('')
  const item = useResource<DocumentRecord>(path, true)
  const history = useResource<Page<Version>>(path + '/versions?limit=20&offset=' + offset, true)
  const indexing = useResource<IndexingStatus>(path + '/indexing', true)
  const permissions = useResource<PermissionBody>(options.isAdmin ? path + '/permissions' : null)
  const fromHistory = history.data?.items.find((entry) => entry.id === versionId)
  const linked = useResource<Version>(versionId && !fromHistory ? path + '/versions/' + versionId : null)
  const version = versionId ? fromHistory ?? linked.data : item.data?.latest
  const versionPath = path + '/versions/' + version?.id
  const { reload } = item
  const reloadHistory = history.reload
  const processing = history.data?.items.some((entry) => ['pending', 'processing'].includes(entry.processing.state)) ||
    (!!item.data && ['pending', 'processing'].includes(item.data.latest.processing.state))
  usePolling(processing, reload, item.loading)
  usePolling(processing, reloadHistory, history.loading)
  usePolling(['pending', 'processing', 'awaiting_ingestion'].includes(indexing.data?.state ?? '') && !item.data?.archived_at,
    indexing.reload, indexing.loading)
  const { busy, error, run } = useOperation()

  function updated(text: string) {
    setNotice(text)
    reload()
    reloadHistory()
    changed()
  }

  return <Modal id="document-details" labelId="document-details-heading" className="document-drawer" open onDismiss={close}>
    <div className="document-drawer-body">
      <header className="document-drawer-header">
        <h2 id="document-details-heading">Document details</h2>
        <IconButton label="Close document details" icon={X} onClick={close} />
      </header>
      {item.error || !item.data ? <ResourceStatus error={item.error} retry={reload} /> : <>
        <section className="document-drawer-section" aria-label="Document metadata">
          <h3>{item.data.title}</h3>
          <p>{visibilityLabels[item.data.visibility]} · {item.data.archived_at ? 'Archived' : 'Active'}</p>
          {item.data.department_id && <p>Department · {options.departments.find((department) => department.id === item.data?.department_id)?.name ?? 'Restricted department'}</p>}
          <p>{item.data.current_version_id ? 'A published version is available.' : 'No version has been published.'}</p>
          {notice && <p className="form-notice" role="status">{notice}</p>}
          {error && <p className="form-error" role="alert">{error}</p>}
        </section>
        <section className="document-drawer-section" aria-label="Semantic indexing">
          <h3>Semantic indexing</h3>
          {indexing.error || !indexing.data ? <ResourceStatus error={indexing.error} retry={indexing.reload} /> : <>
            <p role="status">{({ disabled: 'Disabled', awaiting_ingestion: 'Awaiting a published version', pending: 'Pending',
              processing: 'Generating embeddings', ready: 'Indexed', failed: 'Indexing failed' })[indexing.data.state]}
              {indexing.data.state === 'ready' && ` · ${indexing.data.passage_count} passages`}
              {indexing.data.attempts > 0 && ` · Attempt ${indexing.data.attempts} of ${indexing.data.max_attempts}`}</p>
            {indexing.data.error_code === 'embedding_model_unavailable' && <p className="form-error">The local embedding model was unavailable.</p>}
            {indexing.data.can_retry && <button type="button" className="button button--secondary" disabled={busy}
              onClick={() => void run(async () => {
                await request(path + '/indexing/retry', { method: 'POST' })
                indexing.reload()
              })}>Retry indexing</button>}
          </>}
        </section>
        <section className="document-drawer-section" aria-labelledby="document-versions-heading">
          <h3 id="document-versions-heading">Version history</h3>
          {history.error || !history.data ? <ResourceStatus error={history.error} retry={reloadHistory} /> : <>
            <ol className="document-history">
              {history.data.items.map((entry) => <li key={entry.id}>
                <button type="button" className="button button--secondary" aria-pressed={entry.id === version?.id}
                  onClick={() => setVersionId(entry.id)}>Version {entry.number}</button>
                <span>{jobLabels[entry.processing.stage]}{entry.id === item.data?.current_version_id ? ' · Published' : ''}</span>
              </li>)}
            </ol>
            <Pagination page={history.data} change={setOffset} />
          </>}
        </section>
        {versionId && !version && <ResourceStatus error={linked.error} retry={linked.reload} />}
        {version && <section className="document-drawer-section" aria-label="Selected version metadata">
          <h3>Version {version.number} · {jobLabels[version.processing.stage]}</h3>
          <dl className="document-facts">
            <div><dt>Original</dt><dd>{version.filename}</dd></div>
            <div><dt>Uploaded by</dt><dd>{version.uploader}</dd></div>
            <div><dt>Uploaded</dt><dd>{new Date(version.created_at).toLocaleString()}</dd></div>
            <div><dt>Size</dt><dd>{version.size_bytes.toLocaleString()} bytes</dd></div>
            <div><dt>SHA-256</dt><dd><code>{version.checksum}</code></dd></div>
            <div><dt>Attempts</dt><dd>{version.processing.attempts}</dd></div>
          </dl>
          {version.processing.error_code && <p role="status" className="form-error">
            {failureMessages[version.processing.error_code] ?? 'Ingestion failed.'}</p>}
          {item.data.can_manage && !item.data.archived_at && version.processing.state === 'failed' &&
            <button className="button button--secondary" type="button" disabled={busy}
              onClick={() => void run(async () => {
                await request(versionPath + '/retry', { method: 'POST' })
                updated('Retry queued.')
              })}>Retry ingestion</button>}
        </section>}
        {version?.processing.state === 'ready' && (citation && version.id === initialVersion
          ? <CitedSource path={versionPath} citation={citation} />
          : <VersionContent key={version.id} version={version} path={versionPath} />)}
        {item.data.can_manage && !item.data.archived_at && settings && <section className="document-drawer-section" aria-label="Document changes">
          <h3>Replace file</h3>
          <UploadForm path={path + '/versions'} limits={settings} single onUploaded={() => {
            setVersionId(''); updated('Replacement queued. The published version stays available.')
          }} />
          {confirm && <p className="form-notice">Archive this document and keep its version history?</p>}
          <div className="identity-action-row">
            <button className="button button--secondary" type="button" disabled={busy} onClick={() => {
              if (!confirm) { setConfirm(true); return }
              void run(async () => {
                await request(path + '/archive', { method: 'POST' })
                updated('Document archived.')
                setConfirm(false)
              })
            }}>{confirm ? 'Confirm archive' : 'Archive document'}</button>
            {confirm && <button className="button button--secondary" type="button" onClick={() => setConfirm(false)}>Cancel</button>}
          </div>
        </section>}
        {options.isAdmin && <section className="document-drawer-section" aria-label="Document permissions">
          <h3>Permissions</h3>
          {permissions.error || !permissions.data ? <ResourceStatus error={permissions.error} retry={permissions.reload} /> :
            <PermissionsForm path={path + '/permissions'} initial={permissions.data} options={options}
              changed={() => updated('Permissions saved.')} />}
        </section>}
      </>}
    </div>
  </Modal>
}
