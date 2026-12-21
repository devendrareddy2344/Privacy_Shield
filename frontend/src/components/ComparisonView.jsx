import React from 'react'
import { ArrowRight, CheckCircle2, FileText, Send, Sparkles, ShieldCheck, ShieldAlert } from 'lucide-react'
import { OriginalHighlight, TokenHighlight } from './EntityHighlight'

const steps = [
  { title: 'Original message', sub: 'Your workspace', icon: FileText, tone: 'original' },
  { title: 'Sent to AI', sub: 'Private details hidden', icon: Send, tone: 'outgoing' },
  { title: 'Final response', sub: 'Details restored locally', icon: Sparkles, tone: 'final' },
]

export function ComparisonView({ message, result, busy, status }) {
  return <section className="comparison-section">
    <div className="section-title">
      <div><div className="eyebrow">WORKFLOW</div><h2>Message comparison</h2></div>
      {result && <span className="protected"><ShieldCheck size={15} /> Protected</span>}
      {status && <span className="blocked"><ShieldAlert size={15} /> {status}</span>}
    </div>
    <div className="comparison-grid">
      {steps.map(({ title, sub, icon: Icon, tone }, i) => <article className={'stage ' + tone} key={tone}>
        <div className="stage-head">
          <div className="stage-icon"><Icon size={18} /></div>
          <div><h3>{title}</h3><p>{sub}</p></div>
          <span className="stage-number">0{i + 1}</span>
        </div>
        <div className="stage-body">
          {i === 0 ? <OriginalHighlight text={message} entities={result?.entities} />
            : result ? (i === 1 ? <TokenHighlight text={result.sent_message} /> : result.final_response)
            : <span className="empty-stage">{busy ? 'Processing securely…' : 'Process a message to view this stage.'}</span>}
        </div>
        <div className="stage-foot">
          {i === 0 ? <><FileText size={14} /> Local input</> : i === 1 ? <><ArrowRight size={14} /> {result ? 'Validated outbound text' : 'Awaiting validation'}</> : <><CheckCircle2 size={14} /> {result ? 'Restoration complete' : 'Awaiting response'}</>}
        </div>
      </article>)}
    </div>
  </section>
}

