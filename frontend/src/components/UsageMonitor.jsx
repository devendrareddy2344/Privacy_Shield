import React, { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../services/api'

const number = value => value.toLocaleString()
const percent = value => value == null ? '—' : (value * 100).toFixed(1) + '%'

function LimitTile({ label, value, limit }) {
  return <div className="count-tile">
    <span>{label}</span><strong>{number(value)}</strong>
    <small>{limit == null ? 'Reference limit not set' : 'of ' + number(limit)}</small>
    {limit != null && <div className="usage-track"><i style={{ width: Math.min(100, value / limit * 100) + '%' }} /></div>}
  </div>
}

export function UsageMonitor() {
  const [days, setDays] = useState(28)
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const data = await api.usage(days)
        if (active) { setReport(data); setError('') }
      } catch {
        if (active) { setReport(null); setError('Local usage metrics are unavailable. Check the backend.') }
      }
    }
    load()
    const timer = setInterval(load, 15000)
    return () => { active = false; clearInterval(timer) }
  }, [days, refresh])

  function selectDays(value) {
    if (value === days) return
    setReport(null); setDays(value)
  }

  return <>
    <p className="modal-description">Gemini calls made by this Privacy Shield backend. Refreshes every 15 seconds. Other apps in your Google project are outside this view.</p>
    <div className="usage-toolbar">
      <div className="usage-period" aria-label="Reporting period">
        {[1, 7, 28].map(d => <button key={d} aria-pressed={days === d} onClick={() => selectDays(d)}>
          {d === 1 ? 'Today' : d + ' days'}</button>)}
      </div>
      <button className="secondary" onClick={() => setRefresh(n => n + 1)}><RefreshCw size={14} /> Refresh</button>
    </div>
    {error && <p className="case-bad" role="alert">{error}</p>}
    {!report && !error && <p className="modal-description">Loading usage…</p>}
    {report && <>
      <p className="summary-note">Model: {report.model} · Daily windows use Pacific time.</p>
      {report.dropped_since_start > 0 && <p className="case-bad">Some metrics could not be saved since the backend started.</p>}
      <h3 className="modal-subtitle">Current usage</h3>
      <div className="metrics">
        <LimitTile label="Requests / minute" value={report.minute.requests} limit={report.limits.rpm} />
        <LimitTile label="Input tokens / minute" value={report.minute.input_tokens} limit={report.limits.input_tpm} />
        <LimitTile label="Requests today" value={report.today.requests} limit={report.limits.rpd} />
      </div>
      {report.minute.input_reports < report.minute.requests &&
        <p className="summary-note">Some recent calls have no reported input token count. Input usage may be understated.</p>}
      <h3 className="modal-subtitle">Selected period</h3>
      <div className="metrics">
        {[['Requests', number(report.period.requests)], ['Success rate', percent(report.period.success_rate)],
          ['Errors', number(report.period.errors)], ['Rate limited (429)', number(report.period.rate_limited)],
          ['Input tokens', number(report.period.input_tokens)], ['Output tokens', number(report.period.output_tokens)]]
          .map(([label, value]) => <div className="count-tile" key={label}><span>{label}</span><strong>{value}</strong></div>)}
      </div>
      <p className="summary-note">Token totals use provider-reported counts. Input counts were available for {report.period.input_reports} of {report.period.requests} calls. Output counts were available for {report.period.output_reports}. Missing counts are excluded.</p>
      <h3 className="modal-subtitle">Daily requests</h3>
      <div className="table-wrap usage-table"><table>
        <thead><tr><th>Date</th><th>Requests</th><th>Errors</th><th>429</th></tr></thead>
        <tbody>{report.daily.map(day => <tr key={day.date}><td>{day.date}</td>
          <td>{number(day.requests)}</td><td>{number(day.errors)}</td><td>{number(day.rate_limited)}</td></tr>)}</tbody>
      </table></div>
      <p className="summary-note">Reference limits are configured locally and do not enforce or fetch Google quotas. <a href="https://aistudio.google.com/rate-limit?timeRange=last-28-days" target="_blank" rel="noreferrer">View Google’s project limits</a>.</p>
    </>}
  </>
}

