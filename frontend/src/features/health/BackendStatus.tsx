import { RefreshCw, Server } from 'lucide-react'
import { IconTile } from '../../components/ui'
import { useConnection } from './connection'

export function BackendStatus() {
  const { connection, checkAgain } = useConnection()

  return (
    <section className="panel service-panel" aria-labelledby="backend-heading">
      <IconTile icon={Server} accent="teal" />
      <div className="service-panel__details">
        <h2 id="backend-heading">Backend connection</h2>
        <div role="status" aria-atomic="true" className="service-panel__status">
          {connection.state === 'loading' && <p>Checking backend…</p>}
          {connection.state === 'connected' && (
            <p><span className="service-panel__connected">Connected</span> · <span>{connection.health.service} · v{connection.health.version}</span></p>
          )}
          {connection.state === 'failed' && (
            <p><span className="service-panel__failed">Connection failed</span> · Check the API server and frontend API URL, then retry.</p>
          )}
        </div>
      </div>
      <button className="button button--secondary service-panel__action" type="button" onClick={checkAgain}
        disabled={connection.state === 'loading'}>
        <RefreshCw size={15} aria-hidden="true" />{connection.state === 'failed' ? 'Retry' : 'Check again'}
      </button>
    </section>
  )
}

export function BackendIndicator({ announce }: { announce: boolean }) {
  const { connection } = useConnection()
  const label = { loading: 'Checking API', connected: 'API connected', failed: 'API unavailable' }[connection.state]
  return (
    <span className="api-indicator" data-state={connection.state} aria-live={announce ? 'polite' : undefined}>
      <span className="api-indicator__dot" aria-hidden="true" /><span>{label}</span>
    </span>
  )
}
