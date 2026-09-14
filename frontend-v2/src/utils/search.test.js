import { expect, it } from 'vitest'
import { matchesSearch } from './search'

it('finds accented region names with unaccented and padded queries', () => {
  expect(matchesSearch('São Paulo SP', ' SAO PAULO ')).toBe(true)
  expect(matchesSearch('Brasília DF', 'brasilia')).toBe(true)
  expect(matchesSearch('Rio de Janeiro RJ', 'SP')).toBe(false)
  expect(matchesSearch(undefined, '')).toBe(true)
})
