import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { UsersRound } from 'lucide-react'
import { EmptyState, PageHeading } from '../../components/ui'
import { useAuth } from '../auth/auth'
import { DataTable, Pagination, ResourceStatus } from './IdentityUi'
import { roleNames } from './models'
import type { Department, Role, UserRecord } from './models'
import { useOperation, useResource } from './useResource'
import type { Page } from './useResource'

function DepartmentField({ options, value = '' }: { options: Department[]; value?: string }) {
  return <label>Department<select name="department" defaultValue={value}>
    <option value="">Unassigned</option>
    {options.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
  </select></label>
}

function useDepartmentChoices() {
  const { request } = useAuth()
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<{ items: Department[]; error?: string }>()
  useEffect(() => {
    const controller = new AbortController()
    async function fetchAll() {
      const items: Department[] = []
      let offset = 0
      let total: number
      do {
        const page = await request<Page<Department>>('/departments?limit=100&offset=' + offset, { signal: controller.signal })
        items.push(...page.items)
        total = page.total
        offset += page.limit
        if (!page.items.length) break
      } while (offset < total)
      return items
    }
    void fetchAll().then(
      (items) => { if (!controller.signal.aborted) setResult({ items }) },
      () => { if (!controller.signal.aborted) setResult({ items: [], error: 'Unable to load department choices.' }) },
    )
    return () => controller.abort()
  }, [attempt, request])
  return { result, retry: () => { setResult(undefined); setAttempt((value) => value + 1) } }
}

function NewUser({ departments, onCreated }: { departments: Department[]; onCreated: () => void }) {
  const { request } = useAuth()
  const { busy, error, run } = useOperation()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    void run(async () => {
      await request('/users', { method: 'POST', json: {
        email: data.get('email'), display_name: data.get('display_name'), password: data.get('password'),
        department_id: data.get('department') || null,
      } })
      form.reset()
      onCreated()
    })
  }

  return <section className="panel management-card" aria-labelledby="add-user-heading">
    <div className="panel-heading"><h2 id="add-user-heading">Create account</h2></div>
    <form className="identity-form" onSubmit={submit}>
      <label>Display name<input name="display_name" maxLength={100} required /></label>
      <label>Email address<input name="email" type="email" maxLength={254} autoComplete="off" required /></label>
      <label>Initial password<input name="password" type="password" minLength={12} maxLength={128}
        autoComplete="new-password" required /></label>
      <DepartmentField options={departments} />
      <p className="form-help">New accounts start with the Employee role.</p>
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="button button--primary" type="submit" disabled={busy}>Create account</button>
    </form>
  </section>
}

function UserEditor({ user, departments, roles, onChange }: {
  user: UserRecord; departments: Department[]; roles: Role[]; onChange: (user: UserRecord) => void
}) {
  const { request } = useAuth()
  const { busy, error, run } = useOperation()
  const [confirm, setConfirm] = useState(false)
  const [roleSelection, setRoleSelection] = useState(user.roles)
  const path = '/users/' + user.id

  function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    void run(async () => onChange(await request<UserRecord>(path, { method: 'PATCH', json: {
      display_name: data.get('display_name'), department_id: data.get('department') || null,
    } })))
  }

  function saveRoles(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void run(async () => onChange(await request<UserRecord>(path + '/roles', {
      method: 'PUT', json: { roles: roleSelection },
    })))
  }

  function toggleStatus() {
    if (user.is_active && !confirm) { setConfirm(true); return }
    void run(async () => {
      const updated = await request<UserRecord>(path + '/status', {
        method: 'PATCH', json: { is_active: !user.is_active },
      })
      setConfirm(false)
      onChange(updated)
    })
  }

  return <section className="panel management-card" aria-labelledby="edit-user-heading">
    <div className="panel-heading"><h2 id="edit-user-heading">Manage {user.display_name}</h2></div>
    <form className="identity-form" onSubmit={saveProfile}>
      <label>Display name<input name="display_name" defaultValue={user.display_name} maxLength={100} required /></label>
      <DepartmentField options={departments} value={user.department_id ?? ''} />
      <button className="button button--secondary" type="submit" disabled={busy}>Save profile</button>
    </form>
    <form className="identity-form identity-form--divided" onSubmit={saveRoles}>
      <fieldset className="role-options">
        <legend>Assigned roles</legend>
        {roles.map(({ code, name }) => <label key={code}>
          <input type="checkbox" checked={roleSelection.includes(code)} onChange={(event) => {
            const checked = event.target.checked
            setRoleSelection((current) => checked ? [...current, code] : current.filter((role) => role !== code))
          }} />{name}
        </label>)}
      </fieldset>
      <button className="button button--secondary" type="submit" disabled={busy || !roleSelection.length}>Save roles</button>
    </form>
    <div className="identity-form identity-form--divided">
      {confirm && <p className="form-notice">Deactivation blocks sign-in and ends this account’s active sessions.</p>}
      <div className="identity-action-row">
        <button className="button button--secondary" type="button" onClick={toggleStatus} disabled={busy}>
          {user.is_active ? (confirm ? 'Confirm deactivation' : 'Deactivate account') : 'Activate account'}
        </button>
        {confirm && <button className="button button--secondary" type="button" onClick={() => setConfirm(false)}>Cancel</button>}
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
    </div>
  </section>
}

export function UsersPage() {
  const [offset, setOffset] = useState(0)
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<UserRecord>()
  const [notice, setNotice] = useState('')
  const { state, refreshProfile } = useAuth()
  const roleList = useResource<Role[]>('/roles')
  const departmentChoices = useDepartmentChoices()
  const users = useResource<Page<UserRecord>>('/users?limit=20&offset=' + offset + '&q=' + encodeURIComponent(query))
  const departments = departmentChoices.result?.items ?? []

  function afterChange(updated: UserRecord) {
    setSelected(updated)
    setNotice('Account changes saved.')
    users.reload()
    if (state.kind === 'authenticated' && state.user.id === updated.id) void refreshProfile().catch(() => undefined)
  }

  return <>
    <PageHeading title="User Management" description="Manage accounts, assigned roles, and department membership." />
    {notice && <p className="form-notice management-notice" role="status">{notice}</p>}
    <div className="management-layout">
      <section className="panel management-card" aria-labelledby="user-directory-heading">
        <div className="panel-heading"><h2 id="user-directory-heading">User directory</h2></div>
        <form className="directory-search" onSubmit={(event) => {
          event.preventDefault()
          setOffset(0)
          setQuery(String(new FormData(event.currentTarget).get('query')).trim())
        }}>
          <label className="sr-only" htmlFor="user-query">Search accounts</label>
          <input id="user-query" name="query" type="search" placeholder="Search name or email" maxLength={100} />
          <button className="button button--secondary" type="submit">Search</button>
        </form>
        {!users.data ? <ResourceStatus error={users.error} retry={users.reload} /> : <>
          {users.data.items.length ? <DataTable title="User accounts" columns={['Account', 'Roles', 'Status', 'Manage']}>
            {users.data.items.map((user) => <tr key={user.id}>
              <td><strong>{user.display_name}</strong><small>{user.email}</small></td>
              <td>{user.roles.map((role) => roleNames[role] ?? role).join(', ')}</td>
              <td><span className="record-status" data-state={user.is_active ? 'active' : 'disabled'}>{user.is_active ? 'Active' : 'Disabled'}</span></td>
              <td><button className="button button--secondary" type="button" aria-label={'Manage ' + user.display_name}
                onClick={() => { setSelected(user); setNotice('') }}>Manage</button></td>
            </tr>)}
          </DataTable> : <EmptyState icon={UsersRound} title="No matching accounts" description="Try another search or create an account." />}
          <Pagination page={users.data} change={setOffset} />
        </>}
      </section>
      <div className="management-aside">
        {!departmentChoices.result || departmentChoices.result.error ?
          <div className="panel"><ResourceStatus error={departmentChoices.result?.error} retry={departmentChoices.retry} /></div> :
          <NewUser departments={departments} onCreated={() => { setNotice('Account created.'); users.reload() }} />}
        {selected && (!roleList.data || !departmentChoices.result || departmentChoices.result.error ?
          <div className="panel"><ResourceStatus error={roleList.error || departmentChoices.result?.error}
            retry={() => { roleList.reload(); departmentChoices.retry() }} /></div> :
          <UserEditor key={selected.id + ':' + selected.roles.join(',')} user={selected} departments={departments}
            roles={roleList.data} onChange={afterChange} />)}
      </div>
    </div>
  </>
}
