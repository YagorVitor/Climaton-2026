import { BarChart3, ChevronLeft, Map, MapPin, ShieldCheck } from './common/Icons'
import { lazy, Suspense, useState } from 'react'
import { percent, problemTitle, score } from '../format'
import { PriorityBadge } from './Dashboard'
import { matchesSearch } from '../utils/search'
import Brand from './common/Brand'

const MapContainer = lazy(() => import('./map/MapContainer'))

export function PublicDashboard({ items, regions, assessmentRegions = [], loading, error, onMap }) {
  const [query, setQuery] = useState('')
  const matches = (city, state) => matchesSearch(`${city} ${state}`, query)
  const filteredRegions = regions.filter((region) => matches(region.region_name, region.state_code))
  const filteredItems = items.filter((item) => matches(item.jurisdiction_city, item.jurisdiction_state))
  const filteredAssessments = assessmentRegions.filter((region) => matches(region.region_name, region.state_code))
  return (
    <main className="mx-auto max-w-6xl px-5 py-10 sm:px-8">
      <div className="flex flex-wrap items-end justify-between gap-5">
        <div><span className="eyebrow">Consulta aberta · sem login</span><h1 className="mt-2 font-display text-4xl font-extrabold tracking-[-0.04em] text-ink">Dados públicos</h1><p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-500">Explore as avaliações de governança da base ClimatonBrasil. Aqui você consulta dados publicados; o assistente IA e a criação de planos ficam na área do gestor.</p></div>
        <button className="button button--secondary" onClick={onMap}><Map size={17} /> Abrir mapa</button>
      </div>
      {!loading && <div className="public-overview"><div><strong>{assessmentRegions.length}</strong><span>regiões com avaliação</span></div><div><strong>{regions.length}</strong><span>regiões com prioridades publicadas</span></div><div><strong>{items.length}</strong><span>casos aprovados para consulta</span></div></div>}
      <label className="field mt-6"><span>Buscar município, região ou UF</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Ex.: Brasília ou DF" /></label>
      {loading && <p role="status" className="mt-4 text-sm text-slate-600">Atualizando dados públicos…</p>}
      <div className="mt-9 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {filteredAssessments.map((region) => <article key={`assessment:${region.id}`} className="rounded-[24px] border border-teal-100 bg-white p-5 shadow-sm"><span className="eyebrow">{region.region_type} · Maturidade climática</span><h2 className="mt-4 font-display text-xl font-bold text-ink">{region.region_name}/{region.state_code}</h2><p className="mt-3 text-sm text-slate-600">{region.evaluated_count} de {region.item_count} itens avaliados · cobertura {percent(region.item_count ? region.evaluated_count / region.item_count : null)}</p><p className="mt-3 text-xs text-slate-500">Fonte: ClimatonBrasil · avaliação {region.assessment_version || 'não informada'}. A maturidade da governança é diferente da prioridade de ação.</p></article>)}
        {filteredRegions.flatMap((region) => region.items.map((item) => (
          <article key={`${region.id}:${item.id}`} className="rounded-[24px] border border-emerald-100 bg-white p-5 shadow-sm">
            <PriorityBadge band={item.priority_band} /><span className="ml-2 text-xs text-slate-500">#{item.rank} na região</span>
            <h2 className="mt-4 font-display text-xl font-bold text-ink">{region.region_name}/{region.state_code}</h2>
            <p className="mt-3 text-xs leading-relaxed text-slate-600">{problemTitle(item)}</p>
            <div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-4 text-[10px] text-slate-500"><MapPin size={14} /> {item.axis_name} · {score(item.priority_score)} pontos</div>
          </article>
        )))}
        {filteredItems.map((item) => <article key={item.id} className="rounded-[24px] border border-violet-100 bg-white p-5 shadow-sm"><span className="inline-flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-widest text-violet-700"><i className="h-2 w-2 rounded-full bg-violet-600" /> Benchmark aprovado</span><h2 className="mt-4 font-display text-xl font-bold text-ink">{item.jurisdiction_city}/{item.jurisdiction_state}</h2><p className="mt-3 text-xs leading-relaxed text-slate-600">{item.public_summary}</p><div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-4 text-[10px] text-slate-500"><MapPin size={14} /> {item.axis_name} · {item.component_identifier}.{item.item_identifier}</div></article>)}
        {!loading && !error && !filteredItems.length && !filteredRegions.length && !filteredAssessments.length && <div className="rounded-2xl border border-dashed border-slate-300 p-7 text-sm text-slate-500">Nenhum dado público encontrado para esta busca.</div>}
      </div>
    </main>
  )
}

export default function PublicExperience({ publicCases, publicRegions, assessmentRegions, loading, error, onRetry, onExit, authenticated = false }) {
  const [view, setView] = useState('panel')
  return (
    <div className="min-h-screen bg-sand workspace-shell">
      <header className="workspace-header public-header">
        <Brand />
        <nav className="workspace-nav" aria-label="Consulta pública"><button className={view === 'panel' ? 'active' : ''} aria-pressed={view === 'panel'} onClick={() => setView('panel')}><BarChart3 size={17} /> Avaliações</button><button className={view === 'map' ? 'active' : ''} aria-pressed={view === 'map'} onClick={() => setView('map')}><Map size={17} /> Mapa público</button></nav>
        <button className="text-button" onClick={onExit}><ChevronLeft size={16} /> {authenticated ? 'Voltar ao assistente' : 'Entrar como gestor'}</button>
      </header>
      {error && <div className="global-error" role="alert"><span>{error}</span><button type="button" onClick={onRetry} disabled={loading}>Tentar novamente</button></div>}
      {view === 'map' ? <Suspense fallback={<div className="page-loader">Preparando mapa público…</div>}><MapContainer role="citizen" publicCases={publicCases} publicRegions={publicRegions} assessmentRegions={assessmentRegions} onPanel={() => setView('panel')} /></Suspense> : <PublicDashboard items={publicCases} regions={publicRegions} assessmentRegions={assessmentRegions} loading={loading} error={error} onMap={() => setView('map')} />}
    </div>
  )
}
