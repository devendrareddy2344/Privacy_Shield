import axios from 'axios'

const client = axios.create({ timeout: 45000 })
export const api = {
  health: () => client.get('/health').then(r => r.data),
  samples: () => client.get('/api/samples').then(r => r.data),
  process: (message, session_id, mode) => client.post('/api/process', { message, session_id, mode }).then(r => r.data),
  evaluate: () => client.post('/api/evaluate', {}).then(r => r.data),
  usage: days => client.get('/api/usage', { params: { days } }).then(r => r.data),
}

