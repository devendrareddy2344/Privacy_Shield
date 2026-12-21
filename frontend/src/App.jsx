import React, { useEffect, useRef, useState } from 'react'
import { ShieldCheck, Shield, LockKeyhole, ArrowRight, X, AlertTriangle, BookOpen, BarChart3 } from 'lucide-react'
import { Header } from './components/Header'
import { MessageInput } from './components/MessageInput'
import { ComparisonView } from './components/ComparisonView'
import { DetectionSummary } from './components/DetectionSummary'
import { categories } from './components/EntityHighlight'
import { api } from './services/api'
import { UsageMonitor } from './components/UsageMonitor'

const initialMessage = 'Contact Ravi Kumar at 98765 43210 regarding order 45678. Please send the invoice to ravi@example.com.'
const percent = n => (n * 100).toFixed(1) + '%'

function Modal({ title, onClose, children }) {
  const ref = useRef(null)
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => { if (dialog.open) dialog.close() }
  }, [])
  return <dialog ref={ref} className="modal" onCancel={onClose} onClick={e => {
    if (e.target === ref.current) onClose()
  }}>
    <div className="modal-heading"><h2>{title}</h2>
      <button className="icon-button" onClick={onClose} aria-label="Close dialog"><X size={20} /></button></div>
    {children}
  </dialog>
}

function Evaluation({ report }) {
  return <>
    <p className="modal-description">Exact entity spans are compared with independently labeled synthetic messages. Scores are per mention.</p>
    <div className="metrics">
      {[['Precision', percent(report.precision)], ['Recall', percent(report.recall)], ['F1 score', percent(report.f1)],
        ['Correct', report.true_positives], ['False positives', report.false_positives], ['Missed', report.missed]]
        .map(([label, value]) => <div className="count-tile" key={label}><span>{label}</span><strong>{value}</strong></div>)}
    </div>
    <h3 className="modal-subtitle">Performance by category</h3>
    <div className="table-wrap"><table><thead><tr><th>Category</th><th>Correct</th><th>False</th><th>Missed</th><th>F1</th></tr></thead>
      <tbody>{categories.map(([key, label]) => <tr key={key}><td>{label}</td>
        <td>{report.categories[key].true_positives}</td><td>{report.categories[key].false_positives}</td>
        <td>{report.categories[key].missed}</td><td>{percent(report.categories[key].f1)}</td></tr>)}</tbody></table></div>
    <h3 className="modal-subtitle">Sample results</h3>
    <div className="case-list">{report.cases.map(c => <div className="case-item" key={c.id}>
      <strong>Sample {c.id}</strong><p>{c.message}</p>
      <p className="case-good">Caught: {c.detected.map(x => x.type + ' · ' + x.text).join(', ') || 'None'}</p>
      <p className={c.missed.length ? 'case-bad' : ''}>Missed: {c.missed.map(x => x.type + ' · ' + x.text).join(', ') || 'None'}</p>
      {c.false_positives.length > 0 && <p className="case-bad">False positives: {c.false_positives.map(x => x.type + ' · ' + x.text).join(', ')}</p>}
    </div>)}</div>
  </>
}

export default function App() {
  const [message, setMessage] = useState(initialMessage)
  const [mode, setMode] = useState('reply')
  const [session] = useState(() => crypto.randomUUID())
  const [connection, setConnection] = useState('checking')
  const [provider, setProvider] = useState('')
  const [providerReady, setProviderReady] = useState(true)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const [modal, setModal] = useState('')
  const [samples, setSamples] = useState([])
  const [report, setReport] = useState(null)
  const [evaluating, setEvaluating] = useState(false)

  useEffect(() => {
    let active = true
    async function start() {
      try {
        const health = await api.health()
        if (!active) return
        setConnection('online'); setProvider(health.provider); setProviderReady(health.provider_ready !== false)
        // Only the local mock may process the synthetic starter automatically.
        if (health.provider === 'mock') {
          const data = await api.process(initialMessage, session, 'reply')
          if (active) setResult(data)
        }
      } catch {
        if (active) { setConnection(c => c === 'online' ? c : 'offline'); setError('Could not initialize the workspace. Check the backend and try again.') }
      } finally { if (active) setBusy(false) }
    }
    start()
    return () => { active = false }
  }, [session])

  function edit(value) { setMessage(value); setResult(null); setError(''); setStatus('') }
  async function process() {
    setBusy(true); setResult(null); setError(''); setStatus('')
    try { setResult(await api.process(message, session, mode)) }
    catch (e) {
      setStatus(e.response?.status === 422 ? 'Blocked' : 'Error')
      setError(e.response?.status === 503 ? 'AI provider configuration is incomplete. Check the Gemini API key in .env and restart the backend.'
        : e.response?.status === 422 ? 'Blocked. Privacy checks failed. Nothing was sent to AI.'
        : e.response?.status === 502 ? 'AI processing failed safely. No response was restored.'
        : 'Processing failed. Check the backend and try again.')
    } finally { setBusy(false) }
  }
  async function openSamples() {
    try { setSamples(await api.samples()); setModal('samples') }
    catch { setError('Could not load samples. Check the backend connection.') }
  }
  async function evaluate() {
    setEvaluating(true)
    try { setReport(await api.evaluate()); setModal('evaluation') }
    catch { setError('Evaluation failed. Check the backend and try again.') }
    finally { setEvaluating(false) }
  }
  return <>
    <Header connection={connection} provider={provider} providerReady={providerReady} onHelp={() => setModal('help')} onUsage={() => setModal('usage')} />
    <main className="workspace">
      <div className="hero">
        <div className="hero-kicker"><span className="kicker-line" /> PRIVACY WORKSPACE</div>
        <h1>Protect every conversation.</h1>
        <p>Hide private details before AI processing and restore them securely in your workspace.</p>
      </div>
      {error && <div className="alert" role="alert"><AlertTriangle size={19} />{error}
        <button className="icon-button" onClick={() => setError('')} aria-label="Dismiss error"><X size={16} /></button></div>}
      <MessageInput message={message} setMessage={edit} mode={mode}
        setMode={v => { setMode(v); setResult(null); setError(''); setStatus('') }} busy={busy}
        onProcess={process} onSamples={openSamples} onClear={() => edit('')} online={connection === 'online'} />
      <ComparisonView message={message} result={result} busy={busy} status={status} />
      <DetectionSummary result={result} onEvaluate={evaluate} online={connection === 'online'} evaluating={evaluating} />
      <footer><LockKeyhole size={14} /> Local detection · Request-scoped restoration</footer>
    </main>
    {modal === 'samples' && <Modal title="Synthetic sample messages" onClose={() => setModal('')}>
      <p className="modal-description">Choose a fictional message to load into the composer.</p>
      <div className="case-list">{samples.map(s => <button className="sample-item" key={s.id}
        onClick={() => { edit(s.message); setModal('') }}>
        <span className="sample-index">{String(s.id).padStart(2, '0')}</span><span>{s.message}</span><ArrowRight size={16} />
      </button>)}</div>
    </Modal>}
    {modal === 'evaluation' && report && <Modal title="Sample evaluation" onClose={() => setModal('')}><Evaluation report={report} /></Modal>}
    {modal === 'usage' && <Modal title="Gemini usage monitor" onClose={() => setModal('')}><UsageMonitor /></Modal>}
    {modal === 'help' && <Modal title="How Privacy Shield works" onClose={() => setModal('')}>
      <div className="help-list">
        <p><Shield size={20} /> <span><strong>Detect locally</strong>Private details are identified on the backend using local rules and a local language model.</span></p>
        <p><LockKeyhole size={20} /> <span><strong>Validate before sending</strong>Detected spans are replaced with tokens. Failed checks block the request.</span></p>
        <p><ShieldCheck size={20} /> <span><strong>Restore locally</strong>Only the backend holds the temporary token mapping. It is cleared after processing.</span></p>
      </div>
    </Modal>}
  </>
}

