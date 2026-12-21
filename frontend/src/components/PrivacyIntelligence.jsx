import React, { useEffect, useState } from 'react'
import { api } from '../services/api'

export function PrivacyIntelligence() {
  const [data, setData] = useState(null)
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [label, setLabel] = useState('')
  const [validator, setValidator] = useState('code')
  const [threshold, setThreshold] = useState(0.8)
  const [risk, setRisk] = useState('high')

  async function refresh() {
    try { setData(await api.intelligence()); setError('') }
    catch { setError('Could not load local intelligence data.') }
  }
  useEffect(() => { refresh() }, [])

  async function action(method, path, body) {
    if (!token) { setError('Enter the administrator token to manage rules.'); return }
    setBusy(true); setError('')
    try {
      await api.ruleAction(method, path, body, token)
      await refresh()
    } catch (e) {
      const detail = e.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Rule action failed.')
    } finally { setBusy(false) }
  }
  const s = data?.summary
  return <>
    <p className="modal-description">Local detection activity and versioned rule management. New proposals require administrator approval.</p>
    {error && <p className="alert" role="alert">{error}</p>}
    {s && <>
      <div className="metrics">
        {[
          ['Sensitive spans', s.total_detected], ['Known', s.known_detected], ['Unknown', s.unknown_detected],
          ['Pending versions', s.pending_versions], ['Discovered categories', s.discovered_categories?.length || 0],
          ['Active rules', s.rule_states.active || 0], ['Disabled', s.rule_states.disabled || 0],
          ['Rejected', s.events.rule_rejected || 0], ['Masking passed', s.masking_success],
          ['Masking failed', s.masking_failure], ['Blocked requests', s.blocked_requests],
          ['False positives reported', s.feedback.false_positive || 0], ['Misses reported', s.feedback.missed || 0],
        ].map(([name, value]) => <div className="count-tile" key={name}><span>{name}</span><strong>{value}</strong></div>)}
      </div>
      <p className="summary-note">System status · {s.system_status}. Feedback counts are administrator reports.</p>
      {!!s.discovered_categories?.length && <p className="summary-note">
        Discovered categories · {s.discovered_categories.join(', ').replaceAll('_', ' ')}
      </p>}
      <h3 className="modal-subtitle">Synthetic evaluation</h3>
      {s.last_synthetic_evaluation && <p className="summary-note">
        Last run {new Date(s.last_synthetic_evaluation.timestamp * 1000).toLocaleString()} ·
        {' '}False positives {s.last_synthetic_evaluation.false_positives} · Missed {s.last_synthetic_evaluation.missed}
      </p>}
      <button className="secondary" disabled={busy} onClick={async () => {
        setBusy(true)
        try { await api.evaluate(); await refresh() }
        catch { setError('Synthetic evaluation failed.') }
        finally { setBusy(false) }
      }}>Run synthetic evaluation</button>
      <h3 className="modal-subtitle">Administrator controls</h3>
      <label className="intel-label">Administrator token
        <input type="password" autoComplete="off" value={token} onChange={e => setToken(e.target.value)} />
      </label>
      <form className="intel-form" onSubmit={e => {
        e.preventDefault(); action('post', 'rules/propose', { label, validator, threshold: Number(threshold), risk })
      }}>
        <label className="intel-label">Configured field label
          <input required value={label} onChange={e => setLabel(e.target.value)} placeholder="e.g. pension identifier" />
        </label>
        <label className="intel-label">Validator
          <select value={validator} onChange={e => setValidator(e.target.value)}>
            {['code', 'digits', 'text', 'card'].map(v => <option key={v}>{v}</option>)}
          </select>
        </label>
        <label className="intel-label">Threshold
          <input type="number" min=".5" max="1" step=".01" value={threshold} onChange={e => setThreshold(e.target.value)} />
        </label>
        <label className="intel-label">Risk
          <select value={risk} onChange={e => setRisk(e.target.value)}>
            {['low', 'medium', 'high', 'critical'].map(v => <option key={v}>{v}</option>)}
          </select>
        </label>
        <button className="secondary" disabled={busy}>Propose rule</button>
      </form>
      <h3 className="modal-subtitle">Rules and version history</h3>
      <div className="case-list">{data.rules.map(r => <div className="case-item" key={r.id}>
        <strong>{r.label} · {r.state}</strong>
        <p>Active version {r.active || '—'} · Latest {r.latest}</p>
        <div className="intel-actions">
          {r.versions.find(v => v.version === r.latest)?.decision === 'pending' && <>
            <button disabled={busy} className="secondary" onClick={() => action('post', 'rules/approve', { rule_id: r.id })}>Approve</button>
            <button disabled={busy} className="secondary" onClick={() => action('post', 'rules/reject', { rule_id: r.id })}>Reject</button>
          </>}
          <button disabled={busy || !r.active} className="secondary" onClick={() =>
            action('put', 'rules/' + r.id, { enabled: r.state !== 'active' })}>{r.state === 'active' ? 'Disable' : 'Enable'}</button>
          <button disabled={busy} className="secondary" onClick={() => action('put', 'rules/' + r.id,
            { threshold: Number(threshold), risk, validator })}>Propose version using settings above</button>
        </div>
        {r.versions.map(v => <p key={v.version}>v{v.version} · {v.decision} · {v.validator} · {v.risk} · threshold {v.threshold}
          {v.decision === 'approved' && v.version !== r.active &&
            <button disabled={busy} className="secondary" onClick={() => action('post', 'rules/' + r.id + '/rollback', { version: v.version })}>Rollback</button>}
        </p>)}
      </div>)}</div>
      <h3 className="modal-subtitle">Report evaluation feedback</h3>
      <div className="intel-actions">{[['false_positive', 'False positive'], ['missed', 'Missed detection']].map(([kind, name]) =>
        <button className="secondary" disabled={busy} key={kind} onClick={() => action('post', 'intelligence/feedback', { kind })}>{name}</button>)}</div>
      <h3 className="modal-subtitle">Audit activity</h3>
      <div className="table-wrap"><table><thead><tr><th>Time</th><th>Event</th><th>Category / status</th><th>Method / risk</th></tr></thead>
        <tbody>{data.audit.map(a => <tr key={a.id}><td>{new Date(a.timestamp * 1000).toLocaleString()}</td>
          <td>{a.event}</td><td>{a.category || a.status || '—'}</td><td>{[a.method, a.risk, a.confidence].filter(x => x != null).join(' · ') || '—'}</td>
        </tr>)}</tbody></table></div>
    </>}
    <button className="secondary" onClick={refresh} disabled={busy}>Refresh</button>
  </>
}
