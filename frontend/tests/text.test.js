import test from 'node:test'
import assert from 'node:assert/strict'
import { splitOriginal, splitTokens } from '../src/services/text.js'

test('highlights Python code-point offsets without splitting emoji', () => {
  const parts = splitOriginal('🙂 Ravi', [{ type: 'PERSON', start: 2, end: 6 }])
  assert.equal(parts[1].text, 'Ravi')
  assert.equal(parts.map(p => p.text).join(''), '🙂 Ravi')
})

test('only known placeholders receive a category', () => {
  const parts = splitTokens('Call [PHONE_1] about [OTHER_1].')
  assert.equal(parts.filter(p => p.type).length, 1)
  assert.equal(parts.find(p => p.type).type, 'PHONE')
})

test('approved custom category placeholders are highlighted', () => {
  const parts = splitTokens('Review [CUSTOM_MEDICAL_RECORD_ID_1].')
  assert.equal(parts.find(p => p.type).type, 'CUSTOM_MEDICAL_RECORD_ID')
})
