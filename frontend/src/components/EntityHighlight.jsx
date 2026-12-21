import React from 'react'
import { splitOriginal, splitTokens } from '../services/text.js'

export const categories = [
  ['PERSON', 'People'], ['PHONE', 'Phone numbers'], ['EMAIL', 'Emails'],
  ['BANK_ACCOUNT', 'Bank accounts'], ['PAN', 'PAN'], ['AADHAAR', 'Aadhaar'], ['GSTIN', 'GSTIN'],
  ['PF_ACCOUNT', 'PF / UAN'],
  ['DATE_OF_BIRTH', 'Birth dates'], ['ADDRESS', 'Addresses'], ['IFSC', 'IFSC codes'],
  ['UPI_ID', 'UPI IDs'], ['IP_ADDRESS', 'IP addresses'], ['DEVICE_ID', 'Device IDs'],
  ['LOAN_ID', 'Loan IDs'],
  ['TEMPORARY_PRIVATE', 'Temporary full-message mask'],
  ['TEMPORARY_ENTITY', 'Temporary entities'],
  ['PRIVATE_INFO', 'Other private details'],
]

export function OriginalHighlight({ text, entities = [] }) {
  return <>{splitOriginal(text, entities).map((part, i) => part.type
    ? <mark className={'entity entity-' + part.type} key={i} title={part.type}>{part.text}</mark>
    : part.text)}</>
}

export function TokenHighlight({ text }) {
  return <>{splitTokens(text).map((part, i) => part.type
    ? <mark key={i} className={'entity entity-' + part.type}>{part.text}</mark>
    : part.text)}</>
}

