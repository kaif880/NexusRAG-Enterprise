import { useState } from 'react'
import type { FormEvent } from 'react'
import { Building2 } from 'lucide-react'
import { EmptyState, PageHeading } from '../../components/ui'
import { useAuth } from '../auth/auth'
import { DataTable, Pagination, ResourceStatus } from './IdentityUi'
import type { Department } from './models'
import { useOperation, useResource } from './useResource'
import type { Page } from './useResource'

export function DepartmentsPage() {
  const { request } = useAuth()
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<Department>()
  const [notice, setNotice] = useState('')
  const departments = useResource<Page<Department>>('/departments?limit=20&offset=' + offset)
  const { busy, error, run } = useOperation()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const name = new FormData(form).get('name')
    void run(async () => {
      await request(editing ? '/departments/' + editing.id : '/departments', {
        method: editing ? 'PATCH' : 'POST', json: { name },
      })
      setNotice(editing ? 'Department updated.' : 'Department created.')
      form.reset()
      setEditing(undefined)
      departments.reload()
    })
  }

  return <>
    <PageHeading title="Departments" description="Set up departments for user assignments and future access policies." />
    {notice && <p className="form-notice management-notice" role="status">{notice}</p>}
    <div className="management-layout">
      <section className="panel management-card" aria-labelledby="department-directory">
        <div className="panel-heading"><h2 id="department-directory">Department directory</h2></div>
        {!departments.data ? <ResourceStatus error={departments.error} retry={departments.reload} /> : <>
          {departments.data.items.length ? <DataTable title="Departments" columns={['Name', 'Created', 'Manage']}>
            {departments.data.items.map((department) => <tr key={department.id}>
              <td><strong>{department.name}</strong></td>
              <td>{new Date(department.created_at).toLocaleDateString()}</td>
              <td><button type="button" className="button button--secondary" aria-label={'Rename ' + department.name}
                onClick={() => { setEditing(department); setNotice('') }}>Rename</button></td>
            </tr>)}
          </DataTable> : <EmptyState icon={Building2} title="No departments yet" description="Create a department to assign users to it." />}
          <Pagination page={departments.data} change={setOffset} />
        </>}
      </section>
      <section className="panel management-card" aria-labelledby="department-form-heading">
        <div className="panel-heading"><h2 id="department-form-heading">{editing ? 'Rename department' : 'Create department'}</h2></div>
        <form key={editing?.id ?? 'new'} className="identity-form" onSubmit={submit}>
          <label>Department name<input name="name" maxLength={100} defaultValue={editing?.name} required /></label>
          {error && <p className="form-error" role="alert">{error}</p>}
          <div className="identity-action-row">
            <button type="submit" className="button button--primary" disabled={busy}>{editing ? 'Save name' : 'Create department'}</button>
            {editing && <button type="button" className="button button--secondary" onClick={() => setEditing(undefined)}>Cancel</button>}
          </div>
        </form>
      </section>
    </div>
  </>
}
