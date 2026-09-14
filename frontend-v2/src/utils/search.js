export function normalizeSearch(text) {
  return String(text || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR').trim()
}

export function matchesSearch(value, query) {
  return normalizeSearch(value).includes(normalizeSearch(query))
}
