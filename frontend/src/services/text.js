export function splitOriginal(text, entities) {
  // Python offsets count Unicode code points, as does Array.from.
  const chars = Array.from(text)
  const parts = []
  let cursor = 0
  for (const entity of entities) {
    if (entity.start < cursor || entity.end > chars.length) continue
    parts.push({ text: chars.slice(cursor, entity.start).join('') })
    parts.push({ type: entity.type, text: chars.slice(entity.start, entity.end).join('') })
    cursor = entity.end
  }
  parts.push({ text: chars.slice(cursor).join('') })
  return parts
}

export function splitTokens(text) {
  return text.split(/(\[(?:PERSON|PHONE|EMAIL|BANK_ACCOUNT|PAN|AADHAAR|GSTIN|PF_ACCOUNT|DATE_OF_BIRTH|ADDRESS|IFSC|UPI_ID|IP_ADDRESS|DEVICE_ID|LOAN_ID|TEMPORARY_PRIVATE|TEMPORARY_ENTITY|PRIVATE_INFO|CUSTOM_[A-Z_]+)_\d+\])/g)
    .map(part => {
      const match = part.match(/^\[([A-Z_]+)_\d+\]$/)
      return { text: part, ...(match ? { type: match[1] } : {}) }
    })
}
