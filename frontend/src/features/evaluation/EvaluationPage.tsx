import { PageHeading } from '../../components/ui'

export function EvaluationPage() {
  return <>
    <PageHeading title="AI Evaluation" description="Review recorded test results. Evaluation runs use the local test harness." />
    <div className="management-aside">
      <section className="panel management-card" aria-labelledby="recorded-evaluation">
        <div className="panel-heading"><h2 id="recorded-evaluation">Phase 10B verification</h2></div>
        <div className="panel-copy">
          <p>The deterministic RAG fixture passed 7 of 7 cases. Both emitted citations were valid, and all five expected abstentions passed.</p>
          <p>Agent verification used real MCP and cached MiniLM with deterministic answers.</p>
        </div>
      </section>
      <section className="panel management-card" aria-labelledby="pending-evaluation">
        <div className="panel-heading"><h2 id="pending-evaluation">Outstanding measurements</h2></div>
        <div className="panel-copy">
          <p>Real Gemma quality and cold and warm inference measurements were skipped after the memory preflight. Human review and reranker measurements remain unavailable.</p>
          <p>See <code>docs/PHASE10B_EVALUATION.md</code> for the scoring criteria and reproduction commands.</p>
        </div>
      </section>
    </div>
  </>
}
