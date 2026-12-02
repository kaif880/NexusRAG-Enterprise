import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Layers3, LockKeyhole, LogOut, Moon, Sun } from 'lucide-react'
import { Link, Navigate, useLocation } from 'react-router'
import { IconButton, IconTile, PageHeading } from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { BackendIndicator } from '../health/BackendStatus'
import { usePreferences } from '../preferences/preferences'
import { useAuth } from './auth'

function AuthFrame({ children }: { children: ReactNode }) {
  const { preferences, setPreference } = usePreferences()
  const dark = preferences.theme === 'dark'
  return (
    <div className="auth-frame">
      <header className="auth-frame__bar">
        <div className="brand">
          <span className="brand__mark"><Layers3 size={21} aria-hidden="true" /></span>
          <div><strong>NexusRAG</strong><small>Enterprise</small></div>
        </div>
        <div className="topbar__actions">
          <BackendIndicator announce />
          <IconButton label={dark ? 'Switch to light theme' : 'Switch to dark theme'} icon={dark ? Sun : Moon}
            onClick={() => setPreference('theme', dark ? 'light' : 'dark')} />
        </div>
      </header>
      <main id="main-content" className="auth-frame__main">{children}</main>
    </div>
  )
}

export function AuthGate({ children }: { children: ReactNode }) {
  const { state } = useAuth()
  const location = useLocation()
  if (state.kind === 'authenticated') return children
  if (state.kind !== 'loading') {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }
  return (
    <AuthFrame>
      <p role="status">Restoring your session…</p>
    </AuthFrame>
  )
}

export function LoginPage() {
  const { state, signIn, retry } = useAuth()
  const location = useLocation()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const redirect = typeof location.state?.from === 'string' ? location.state.from : '/'
  const next = redirect.startsWith('/') && !redirect.startsWith('//') &&
    !redirect.startsWith('/login') && !redirect.includes('\\') ? redirect : '/'

  useEffect(() => { document.title = 'Sign in · NexusRAG Enterprise' }, [])

  if (state.kind === 'authenticated') return <Navigate to={next} replace />

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const inputs = new FormData(form)
    const password = form.elements.namedItem('password')
    setBusy(true)
    setError('')
    try {
      await signIn(String(inputs.get('email')), String(inputs.get('password')))
    } catch (failure) {
      setError(errorMessage(failure, 'Sign-in failed. Check the API connection and try again.'))
    } finally {
      if (password instanceof HTMLInputElement) password.value = ''
      setBusy(false)
    }
  }

  return (
    <AuthFrame>
      <section className="panel auth-card" aria-labelledby="login-heading">
        <IconTile icon={LockKeyhole} accent="teal" />
        <div className="page-heading">
          <h1 id="login-heading">Sign in</h1>
          <p>Use your organization account to open the NexusRAG workspace.</p>
        </div>
        {state.kind === 'guest' && state.expired && <p className="form-notice" role="status">Your session expired. Sign in again to continue.</p>}
        {state.kind === 'unavailable' && <div className="form-notice">
          <p role="status">The session service is temporarily unavailable.</p>
          <button type="button" className="button button--secondary" onClick={retry}>Retry session check</button>
        </div>}
        <form className="identity-form" onSubmit={submit}>
          <label>Email address<input name="email" type="email" autoComplete="username" maxLength={254} required /></label>
          <label>Password<input name="password" type="password" autoComplete="current-password" maxLength={128} required /></label>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button type="submit" className="button button--primary" disabled={busy || state.kind === 'loading'}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </section>
    </AuthFrame>
  )
}

export function AccessDenied() {
  return (
    <section className="unavailable-page">
      <PageHeading title="Access denied" description="Your account does not have permission to open this area." />
      <Link className="button button--primary" to="/">Back to Overview</Link>
    </section>
  )
}

export function SignOutButton({ compact = false }: { compact?: boolean }) {
  const { signOut } = useAuth()
  const [loggingOut, setLoggingOut] = useState(false)
  const [error, setError] = useState('')

  async function submit() {
    setLoggingOut(true)
    setError('')
    try { await signOut() }
    catch (failure) { setError(errorMessage(failure, 'Sign-out failed. Check the API connection and retry.')) }
    finally { setLoggingOut(false) }
  }

  return (
    <div className={compact ? 'compact-signout' : undefined}>
      {compact ?
        <IconButton label="Sign out" icon={LogOut} onClick={submit} disabled={loggingOut} /> :
        <button type="button" className="button button--secondary" onClick={submit} disabled={loggingOut}>
          <LogOut size={16} aria-hidden="true" />{loggingOut ? 'Signing out…' : 'Sign out'}
        </button>}
      {error && <p className="form-error" role="alert">{error}</p>}
    </div>
  )
}
