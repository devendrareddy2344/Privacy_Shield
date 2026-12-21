import axios from 'axios'

const client = axios.create({ timeout: 45000 })
export const api = {
  health: () => client.get('/health').then(r => r.data),
  samples: () => client.get('/api/samples').then(r => r.data),
  preflight: message => client.post('/api/preflight', { message }).then(r => r.data),
  process: (message, session_id, mode) => client.post('/api/process', { message, session_id, mode }, { timeout: 75000 }).then(r => r.data),
  evaluate: () => client.post('/api/evaluate', {}).then(r => r.data),
  usage: days => client.get('/api/usage', { params: { days } }).then(r => r.data),
  intelligence: () => Promise.all([
    client.get('/api/intelligence/summary'), client.get('/api/rules'), client.get('/api/audit')
  ]).then(([summary, rules, audit]) => ({ summary: summary.data, rules: rules.data, audit: audit.data })),
  ruleAction: (method, path, data, token) => client.request({
    method, url: '/api/' + path, data, headers: { 'X-Admin-Token': token }
  }).then(r => r.data),
}

