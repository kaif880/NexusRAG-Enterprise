import { useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { CloudUpload } from 'lucide-react'
import { useAuth } from '../auth/auth'
import type { Department } from '../identity/models'
import { useOperation } from '../identity/useResource'
import { validateFiles, visibilityLabels } from './documents'
import type { Scope, UploadLimits, Visibility } from './documents'

export interface ScopeOptions {
  isAdmin: boolean
  ownDepartment: string | null
  departments: Department[]
}

export function ScopeFields({ value, onChange, options }: {
  value: Scope; onChange: (scope: Scope) => void; options: ScopeOptions
}) {
  const { isAdmin, ownDepartment, departments } = options
  return <>
    <label>Visibility
      <select value={value.visibility} onChange={(event) => {
        const visibility = event.target.value as Visibility
        onChange({ visibility, department_id: visibility === 'department' && !isAdmin ? ownDepartment : null })
      }}>
        {isAdmin && <option value="organization">{visibilityLabels.organization}</option>}
        {(isAdmin || ownDepartment) && <option value="department">{visibilityLabels.department}</option>}
        <option value="private">{visibilityLabels.private}</option>
      </select>
    </label>
    {value.visibility === 'department' && isAdmin && <label>Department
      <select required value={value.department_id ?? ''}
        onChange={(event) => onChange({ ...value, department_id: event.target.value || null })}>
        <option value="">Choose department</option>
        {departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}
      </select>
    </label>}
  </>
}

export function UploadForm({ path, limits, single = false, disabled = false, children, onUploaded }: {
  path: string; limits: UploadLimits; single?: boolean; disabled?: boolean; children?: ReactNode; onUploaded: () => void
}) {
  const { request } = useAuth()
  const input = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<File[]>([])
  const [validation, setValidation] = useState('')
  const [dragging, setDragging] = useState(false)
  const { busy, error, run } = useOperation()
  const maximum = single ? 1 : limits.max_files
  const accessibilityLabel = single ? 'Replacement files' : 'Document files'
  const unavailable = busy || disabled

  function selectFiles(selection: File[]) {
    const message = validateFiles(selection, limits, maximum)
    setValidation(message)
    setFiles(message ? [] : selection)
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const message = validateFiles(files, limits, maximum)
    setValidation(message)
    if (message || unavailable) return
    const data = new FormData()
    for (const file of files) data.append('files', file, file.name)
    void run(async () => {
      await request(path, { method: 'POST', form: data })
      setFiles([])
      if (input.current) input.current.value = ''
      onUploaded()
    })
  }

  return <form className="identity-form" onSubmit={submit} aria-label={single ? 'Upload a replacement' : 'Upload documents'}>
    {children}
    <div className="document-drop" data-dragging={dragging}
      onDragOver={(event) => { event.preventDefault(); if (!unavailable) setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        if (!unavailable) selectFiles(Array.from(event.dataTransfer.files))
      }}>
      <CloudUpload size={22} aria-hidden="true" />
      <p>Drop files here or browse</p>
      <small>Up to {maximum} files · {Math.round(limits.max_file_bytes / 1024 / 1024 * 10) / 10} MiB each</small>
      <input ref={input} type="file" hidden aria-label={accessibilityLabel} multiple={!single}
        accept={limits.formats.map((format) => '.' + format).join(',')} disabled={unavailable}
        onChange={(event) => { selectFiles(Array.from(event.target.files ?? [])); event.target.value = '' }} />
      <button className="button button--secondary" type="button" disabled={unavailable}
        onClick={() => input.current?.click()}>Browse {single ? 'replacement' : 'files'}</button>
    </div>
    {files.length > 0 && <ul className="document-selected" aria-label="Selected files">
      {files.map((file, index) => <li key={file.name + index}>{file.name}</li>)}
    </ul>}
    {(validation || error) && <p className="form-error" role="alert">{validation || error}</p>}
    <button type="submit" className="button button--primary" disabled={unavailable || !files.length}>
      {busy ? 'Uploading…' : single ? 'Upload replacement' : 'Upload documents'}
    </button>
  </form>
}
