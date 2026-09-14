import { expect, it } from 'vitest'
import { benchmarkInScope, regionInScope } from './mapScope'

const benchmark = { jurisdiction_city: 'São Paulo', jurisdiction_state: 'SP', axis_name: 'Água', public_summary: 'Recuperação de nascentes' }
const city = { region_name: 'São Paulo', state_code: 'SP', region_type: 'Município' }

it('restringe agregados à seleção e permite todos na visão nacional', () => {
  expect(regionInScope('brazil', 'assessment:sp')).toBe(true)
  expect(regionInScope('assessment:sp', 'assessment:sp')).toBe(true)
  expect(regionInScope('assessment:sp', 'assessment:rj')).toBe(false)
  expect(regionInScope('local', 'assessment:sp')).toBe(false)
})

it('combina localização, busca e eixo para os benchmarks', () => {
  expect(benchmarkInScope(benchmark, 'local', city, 'nascentes', 'Água')).toBe(true)
  expect(benchmarkInScope(benchmark, 'local', city, 'sao paulo', 'all')).toBe(true)
  expect(benchmarkInScope(benchmark, 'local', city, '', 'Energia')).toBe(false)
  expect(benchmarkInScope(benchmark, 'local', city, 'inexistente', 'all')).toBe(false)
  expect(benchmarkInScope(benchmark, 'local', { ...city, state_code: 'RJ' }, '', 'all')).toBe(false)
  expect(benchmarkInScope(benchmark, 'local', { ...city, region_name: 'Campinas' }, '', 'all')).toBe(false)
  expect(benchmarkInScope(benchmark, 'local', null, '', 'all')).toBe(false)
})

it('inclui municípios de um estado selecionado sem misturar estados', () => {
  expect(benchmarkInScope(benchmark, 'sp', { region_type: 'Estado', state_code: 'SP' }, '', 'all')).toBe(true)
  expect(benchmarkInScope(benchmark, 'rj', { region_type: 'Estado', state_code: 'RJ' }, '', 'all')).toBe(false)
  expect(benchmarkInScope(benchmark, 'brazil', null, '', 'all')).toBe(true)
})
