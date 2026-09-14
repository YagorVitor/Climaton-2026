import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { PublicDashboard } from './PublicExperience'

it('keeps climate coverage accessible when there is no approved ranking', () => {
  const html = renderToStaticMarkup(<PublicDashboard items={[]} regions={[]} assessmentRegions={[{ id: 'df', region_name: 'Brasília', state_code: 'DF', evaluated_count: 30, item_count: 45 }]} />)
  expect(html).toContain('Brasília/DF')
  expect(html).toContain('67%')
  expect(html).not.toContain('Nenhum dado público encontrado')
})

it('preserves the backend priority band instead of painting every priority green', () => {
  const html = renderToStaticMarkup(<PublicDashboard items={[]} regions={[{ id: 'df', region_name: 'Brasília', state_code: 'DF', items: [{ id: 'p', rank: 1, priority_band: 'RED', priority_score: 95, description: 'Planejamento climático', axis_name: 'Governança' }] }]} />)
  expect(html).toContain('priority-badge--red')
  expect(html).toContain('95,0 pontos')
})

it('does not claim no data exists while a public request has failed', () => {
  const html = renderToStaticMarkup(<PublicDashboard items={[]} regions={[]} error="API indisponível" />)
  expect(html).not.toContain('Nenhum dado público encontrado')
})
