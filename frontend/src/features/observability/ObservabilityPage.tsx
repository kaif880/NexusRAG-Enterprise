import { PageHeading } from '../../components/ui'
import { DataTable, ResourceStatus } from '../identity/IdentityUi'
import { useResource } from '../identity/useResource'

interface MonitoringSnapshot {
  retention_seconds: number
  sample_limit: number
  operations: {
    operation: string; count: number; failed: number; success_rate: number | null
    timeouts: number; resource_limits: number; p50_ms: number | null; p95_ms: number | null
  }[]
  models: {
    model: string; calls: number; input_tokens: number | null; output_tokens: number | null
    input_samples: number; output_samples: number
  }[]
  traces: {
    request_id: string; operation: string; outcome: string; duration_ms: number; tool: string | null; model: string | null
  }[]
}

const labels: Record<string, string> = {
  search_api: 'Search API', retrieval: 'Retrieval', answer_api: 'Answer API', generation: 'Model generation',
  agent: 'Agent API', investigation: 'Investigation', mcp: 'MCP tools', approval_execution: 'Approval execution',
}
const ms = (value: number | null) => value === null ? 'Unavailable' : value.toLocaleString() + ' ms'
const tokens = (value: number | null, samples: number, calls: number) =>
  value === null ? 'Unavailable' : `${value.toLocaleString()} (${samples}/${calls} attempts)`

export function ObservabilityPage() {
  const { data, error, loading, reload } = useResource<MonitoringSnapshot>('/monitoring/metrics', true)
  return <>
    <PageHeading title="Observability" description="Review live metrics and sanitized traces for this API process." />
    <div className="management-aside">
      <section className="panel management-card" aria-labelledby="metrics-heading">
        <div className="panel-heading">
          <h2 id="metrics-heading">Operation metrics</h2>
          <button className="button button--secondary" type="button" disabled={loading} onClick={reload}>Refresh</button>
        </div>
        {data && loading && <ResourceStatus retry={reload} />}
        {data ? <>
          <p className="panel-copy">Up to {data.sample_limit.toLocaleString()} recent events within {data.retention_seconds / 60} minutes. Counts restart with the API.</p>
          <DataTable title="Operation metrics" columns={['Operation', 'Events', 'Unsuccessful', 'Success', 'Timeouts', 'Limits', 'p50', 'p95']}>
            {data.operations.map(row => <tr key={row.operation}>
              <th scope="row">{labels[row.operation]}</th><td>{row.count}</td>
              <td>{row.failed}{row.count ? ` (${(row.failed * 100 / row.count).toFixed(1)}%)` : ''}</td>
              <td>{row.success_rate === null ? 'Unavailable' : `${(row.success_rate * 100).toFixed(1)}%`}</td>
              <td>{row.timeouts}</td><td>{row.resource_limits}</td><td>{ms(row.p50_ms)}</td><td>{ms(row.p95_ms)}</td>
            </tr>)}
          </DataTable>
        </> : <ResourceStatus error={error} retry={reload} />}
      </section>
      {data && <>
        <section className="panel management-card">
          <div className="panel-heading"><h2>Model usage</h2></div>
          {data.models.length ? <DataTable title="Model usage" columns={['Model', 'Attempts', 'Input tokens', 'Output tokens']}>
            {data.models.map(model => <tr key={model.model}>
              <th scope="row">{model.model}</th><td>{model.calls}</td>
              <td>{tokens(model.input_tokens, model.input_samples, model.calls)}</td>
              <td>{tokens(model.output_tokens, model.output_samples, model.calls)}</td>
            </tr>)}
          </DataTable> : <p className="panel-copy">No generation attempts in the retained window. Token counts are unavailable.</p>}
          <p className="panel-copy">Cost and memory measurements are unavailable.</p>
        </section>
        <section className="panel management-card">
          <div className="panel-heading"><h2>Recent traces</h2></div>
          {data.traces.length ? <DataTable title="Recent traces" columns={['Request ID', 'Operation', 'Outcome', 'Duration']}>
            {data.traces.map((trace, index) => <tr key={trace.request_id + ':' + index}>
              <td><code>{trace.request_id}</code></td>
              <td>{labels[trace.operation]}{trace.tool ? ' · ' + trace.tool.replaceAll('_', ' ') : trace.model ? ' · ' + trace.model : ''}</td>
              <td>{trace.outcome.replaceAll('_', ' ')}</td><td>{ms(trace.duration_ms)}</td>
            </tr>)}
          </DataTable> : <p className="panel-copy">No traces recorded in the retained window.</p>}
        </section>
      </>}
    </div>
  </>
}
