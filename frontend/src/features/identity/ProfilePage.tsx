import { PageHeading } from '../../components/ui'
import { SignOutButton } from '../auth/AccessPages'
import { useAuth } from '../auth/auth'
import { roleNames } from './models'
import { useOperation } from './useResource'

export function ProfilePage() {
  const { state, refreshProfile } = useAuth()
  const { busy, error, run } = useOperation()
  if (state.kind !== 'authenticated') return null
  const user = state.user

  return <>
    <PageHeading title="My profile" description="Review the account and roles attached to this session." />
    <section className="panel settings-panel profile-panel" aria-labelledby="profile-heading">
      <div className="panel-heading"><h2 id="profile-heading">Account information</h2></div>
      <div className="settings-panel__body">
        <dl className="profile-details">
          <div><dt>Display name</dt><dd>{user.display_name}</dd></div>
          <div><dt>Email address</dt><dd>{user.email}</dd></div>
          <div><dt>Department</dt><dd>{user.department_name ?? 'Unassigned'}</dd></div>
          <div><dt>Roles</dt><dd>{user.roles.map((role) => roleNames[role] ?? role).join(', ')}</dd></div>
        </dl>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="identity-action-row">
          <button className="button button--secondary" type="button" disabled={busy}
            onClick={() => void run(refreshProfile)}>Refresh profile</button>
          <SignOutButton />
        </div>
      </div>
    </section>
  </>
}
