import { matchesSearch, normalizeSearch } from './search'

export function regionInScope(scope, id) {
  return scope === 'brazil' || scope === id
}

export function benchmarkInScope(item, scope, region, query, axis) {
  if (axis !== 'all' && item.axis_name !== axis) return false
  if (!matchesSearch(`${item.jurisdiction_city} ${item.jurisdiction_state} ${item.public_summary} ${item.axis_name}`, query)) return false
  if (scope === 'brazil') return true
  if (!region) return false
  if (normalizeSearch(item.jurisdiction_state) !== normalizeSearch(region.state_code)) return false
  return region.region_type === 'Estado'
    || normalizeSearch(item.jurisdiction_city) === normalizeSearch(region.city || region.region_name)
}
