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
    <p className="summary-note">Misses and false positives are measured against labeled synthetic samples in the evaluation report.</p>
  </section>
}

