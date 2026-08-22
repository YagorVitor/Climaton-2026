export const priorityMeta = {
  RED: { label: 'Alta prioridade', tone: 'red' },
  YELLOW: { label: 'Média prioridade', tone: 'yellow' },
  GREEN: { label: 'Menor prioridade', tone: 'green' },
}

export const diagnosticMessages = {
  PENDING_CONFIGURATION: 'A configuração deste diagnóstico ainda não foi aprovada.',
  PENDING_METHODOLOGY: 'As rubricas metodológicas ainda aguardam aprovação.',
  PENDING_EVIDENCE: 'As evidências ainda não cobrem todos os critérios necessários.',
}

export function problemTitle(problem) {
  const description = String(problem?.description || '').trim()
  const hasVisibleText = description.replace(/[\s\u200B-\u200D\uFEFF]/g, '').length > 0
  return hasVisibleText
    ? description
    : `${problem?.axis_name || 'Governança climática'} · ${problem?.item_identifier || 'item avaliado'}`
}

export function percent(value) {
  if (value === null || value === undefined) return 'Não informada'
  return `${Math.round(Number(value) * 100)}%`
}

export function score(value) {
  return Number(value || 0).toLocaleString('pt-BR', {
    minimumFractionDigits: 1, maximumFractionDigits: 1,
  })
}

export function formatSector(value) {
  return String(value || '')
    .toLowerCase()
    .replaceAll('_', ' ')
    .replace(/^./, (letter) => letter.toUpperCase())
}

export function maskCpf(value) {
  return value.replace(/\D/g, '').slice(0, 11)
    .replace(/(\d{3})(\d)/, '$1.$2')
    .replace(/(\d{3})(\d)/, '$1.$2')
    .replace(/(\d{3})(\d{1,2})$/, '$1-$2')
}

export function maskPhone(value) {
  const digits = value.replace(/\D/g, '').slice(0, 11)
  if (digits.length <= 10) {
    return digits.replace(/(\d{2})(\d)/, '($1) $2').replace(/(\d{4})(\d)/, '$1-$2')
  }
  return digits.replace(/(\d{2})(\d)/, '($1) $2').replace(/(\d{5})(\d)/, '$1-$2')
}

export function maskCep(value) {
  return value.replace(/\D/g, '').slice(0, 8).replace(/(\d{5})(\d)/, '$1-$2')
}
