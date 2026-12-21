import React from 'react'
import { MessageSquareText, Library, Play, Trash2, LoaderCircle } from 'lucide-react'

export function MessageInput({ message, setMessage, mode, setMode, busy, onProcess, onSamples, onClear, online }) {
  return <section className="card composer">
    <div className="section-heading">
      <div className="section-icon"><MessageSquareText size={20} /></div>
      <div><h2>Message composer</h2><p>Enter a customer message or load a synthetic example.</p></div>
    </div>
    <label className="sr-only" htmlFor="message">Customer message</label>
    <textarea id="message" value={message} disabled={busy} maxLength={12000}
      onChange={e => setMessage(e.target.value)} placeholder="Enter a customer message here…" />
    <div className="composer-actions">
      <div className="action-group">
        <button className="secondary" onClick={onSamples} disabled={busy || !online}><Library size={16} /> Load samples</button>
        <button className="text-button" onClick={onClear} disabled={busy || !message}><Trash2 size={16} /> Clear</button>
      </div>
      <div className="action-group">
        <label className="mode-label">Task
          <select value={mode} onChange={e => setMode(e.target.value)} disabled={busy}>
          <option value="email">Draft email reply</option><option value="reply">Write chat reply</option>
          <option value="summary">Summarize</option>
          </select>
        </label>
        <button className="primary" onClick={onProcess} disabled={busy || !online || !message.trim()}>
          {busy ? <LoaderCircle className="spin" size={17} /> : <Play size={16} fill="currentColor" />}
          {busy ? 'Processing…' : 'Process message'}
        </button>
      </div>
    </div>
  </section>
}

