import React from 'react'
import { ScanSearch, BarChart3, ArrowUpRight } from 'lucide-react'
import { categories } from './EntityHighlight'

export function DetectionSummary({ result, onEvaluate, online, evaluating }) {
  const total = result?.entities.length
  return <section className="card summary">
    <div className="summary-heading">
      <div className="section-heading">
        <div className="section-icon mint"><ScanSearch size={20} /></div>
        <div><h2>Detection summary</h2><p>Private details identified in this message.</p></div>
      </div>
      <button className="secondary" onClick={onEvaluate} disabled={!online || evaluating}>
        <BarChart3 size={16} /> {evaluating ? 'Evaluating…' : 'Evaluate samples'} <ArrowUpRight size={14} />
      </button>
    </div>
    <div className="count-grid">
      <div className="count-tile total-tile"><span>Total detected</span><strong>{total ?? '—'}</strong></div>
      {categories.map(([key, label]) => <div className="count-tile" key={key}>
        <span><i className={'dot dot-' + key} />{label}</span><strong>{result ? result.counts[key] : '—'}</strong>
      </div>)}
    </div>
    {result?.privacy_flags?.includes('PF_ACCOUNT_DETECTED') &&
      <p className="pf-flag" role="status">PF / UAN detected. The identifier was masked before AI processing.</p>}
    {result?.privacy_flags?.includes('PF_ACCOUNT_IN_AI_RESPONSE') &&
      <p className="pf-flag" role="alert">A raw PF / UAN identifier appeared in the AI response and was redacted.</p>}
    {result?.privacy_flags?.includes('PRIVATE_DATA_MASKED') &&
      <p className="pf-flag" role="status">Private or unfamiliar details were masked before AI processing.</p>}
    {result?.privacy_flags?.includes('PRIVATE_OUTPUT_REDACTED') &&
      <p className="pf-flag" role="alert">Unexpected private details in the AI response were redacted.</p>}
    {result?.privacy_flags?.includes('AI_PRIVACY_WARNING') &&
      <p className="pf-flag" role="alert">The AI flagged possible private information. Review the reply.</p>}
    {result?.privacy_flags?.includes('TEMPORARY_FULL_MASK') &&
      <p className="pf-flag" role="status">The entire message was temporarily masked. The AI received only a placeholder, so its reply may lack context.</p>}
    {result?.privacy_flags?.includes('TEMPORARY_ENTITY_MASKED') &&
      <p className="summary-note">Additional spaCy entities were masked for this request only.</p>}
    {(!!result?.adaptive_field_ids?.length || !!result?.new_field_count) && <p className="summary-note" role="status">
      Active adaptive categories in this message: {result.adaptive_field_ids?.length || 0}. Newly proposed: {result.new_field_count}.
    </p>}
    <p className="summary-note">Misses and false positives are measured against labeled synthetic samples in the evaluation report.</p>
  </section>
}

