import { useRef, useState } from 'react'
import { ArrowUpLeft, BookOpen, Files, History, MessageSquareText, Send } from 'lucide-react'
import { EmptyState, PageHeading, PreviewNotice } from '../../components/ui'

const examples = [
  'Where can I find the incident escalation policy?',
  'What changed in the latest onboarding guide?',
  'Which runbook covers an application outage?',
]

export function AssistantPage() {
  const [draft, setDraft] = useState('')
  const composer = useRef<HTMLTextAreaElement>(null)

  return (
    <>
      <PageHeading title="AI Assistant" description="Ask questions about enterprise knowledge and review the sources behind each answer." preview />
      <PreviewNotice title="AI service unavailable">
        You can draft a question here. Sending messages and retrieving citations require the future AI service.
      </PreviewNotice>

      <div className="assistant-layout">
        <section className="panel conversation" aria-labelledby="conversation-heading">
          <div className="panel-heading"><MessageSquareText size={18} aria-hidden="true" /><h2 id="conversation-heading">Conversation</h2></div>
          <div className="conversation__body">
            <EmptyState icon={MessageSquareText} title="No messages yet"
              description="Example questions can help you try the composer." />
            <div className="example-questions" aria-labelledby="example-questions-heading">
              <h3 id="example-questions-heading">Example questions</h3>
              {examples.map((example) => (
                <button className="example-question" type="button" key={example} onClick={() => {
                  setDraft(example)
                  composer.current?.focus()
                }}>
                  <span>{example}</span><ArrowUpLeft size={15} aria-hidden="true" />
                </button>
              ))}
            </div>
          </div>
          <div className="composer">
            <label htmlFor="assistant-draft" className="sr-only">Message draft</label>
            <textarea id="assistant-draft" ref={composer} value={draft} onChange={(event) => setDraft(event.target.value)}
              placeholder="Draft a question…" rows={2} aria-describedby="composer-note" />
            <div className="composer__footer">
              <p id="composer-note">Drafts are kept on this page only.</p>
              <button type="button" className="button button--primary" disabled aria-describedby="composer-note">
                <Send size={15} aria-hidden="true" />Send
              </button>
            </div>
          </div>
        </section>

        <aside className="panel conversation-history" aria-labelledby="history-heading">
          <div className="panel-heading"><History size={18} aria-hidden="true" /><h2 id="history-heading">History</h2></div>
          <div className="panel-copy"><h3>No saved conversations</h3><p>Previous conversations will appear here when history is available.</p></div>
        </aside>

        <aside className="panel conversation-sources" aria-label="Sources and document context">
          <section aria-labelledby="sources-heading">
            <div className="panel-heading"><BookOpen size={17} aria-hidden="true" /><h2 id="sources-heading">Source citations</h2></div>
            <div className="panel-copy"><h3>No citations available</h3><p>Answer citations will link to source passages.</p></div>
          </section>
          <section aria-labelledby="context-heading">
            <div className="panel-heading"><Files size={17} aria-hidden="true" /><h2 id="context-heading">Document context</h2></div>
            <div className="panel-copy"><p>Retrieved documents will appear here alongside the conversation.</p></div>
          </section>
        </aside>
      </div>
    </>
  )
}
