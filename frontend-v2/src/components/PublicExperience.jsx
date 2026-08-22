import { BarChart3, ChevronLeft, Map, MapPin, ShieldCheck } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import Brand from './common/Brand'

const MapContainer = lazy(() => import('./map/MapContainer'))

function PublicDashboard({ items, regions, onMap }) {
  return (
    <main className="mx-auto max-w-6xl px-5 py-10 sm:px-8">
      <div className="flex flex-wrap items-end justify-between gap-5">
        <div><span className="eyebrow">Transparência climática</span><h1 className="mt-2 font-display text-4xl font-extrabold tracking-[-0.04em] text-ink">Casos públicos revisados</h1><p className="mt-2 max-w-2xl text-sm text-slate-500">A API pública atual expõe casos benchmark autorizados. Problemas e ações municipais serão exibidos quando seus contratos públicos estiverem disponíveis.</p></div>
        <button className="button button--secondary" onClick={onMap}><Map size={17} /> Abrir mapa</button>
      </div>
      <div className="mt-9 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {regions.flatMap((region) => region.items.map((item) => (
          <article key={`${region.id}:${item.id}`} className="rounded-[24px] border border-emerald-100 bg-white p-5 shadow-sm">
            <span className="inline-flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-widest text-emerald-700"><i className="h-2 w-2 rounded-full bg-emerald-600" /> Prioridade pública #{item.rank}</span>
            <h2 className="mt-4 font-display text-xl font-bold text-ink">{region.region_name}/{region.state_code}</h2>
            <p className="mt-3 text-xs leading-relaxed text-slate-600">{item.description}</p>
            <div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-4 text-[10px] text-slate-500"><MapPin size={14} /> {item.axis_name} · {item.priority_score} pontos</div>
          </article>
        )))}
        {items.map((item) => <article key={item.id} className="rounded-[24px] border border-violet-100 bg-white p-5 shadow-sm"><span className="inline-flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-widest text-violet-700"><i className="h-2 w-2 rounded-full bg-violet-600" /> Benchmark aprovado</span><h2 className="mt-4 font-display text-xl font-bold text-ink">{item.jurisdiction_city}/{item.jurisdiction_state}</h2><p className="mt-3 text-xs leading-relaxed text-slate-600">{item.public_summary}</p><div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-4 text-[10px] text-slate-500"><MapPin size={14} /> {item.axis_name} · {item.component_identifier}.{item.item_identifier}</div></article>)}
        {!items.length && !regions.length && <div className="rounded-2xl border border-dashed border-slate-300 p-7 text-sm text-slate-500">Nenhum dado público georreferenciado foi retornado pela API.</div>}
      </div>
    </main>
  )
}

export default function PublicExperience({ publicCases, publicRegions, assessmentRegions, onExit }) {
  const [view, setView] = useState('map')
  return (
    <div className="min-h-screen bg-sand">
      <header className="app-header">
        <div className="app-header__brand"><Brand /><span className="divider" /><span className="workspace-label"><ShieldCheck size={15} /> Visão cidadã</span></div>
        <nav className="view-switch" aria-label="Modo de visualização"><button className={view === 'map' ? 'active' : ''} onClick={() => setView('map')}><Map size={17} /> Mapa</button><button className={view === 'panel' ? 'active' : ''} onClick={() => setView('panel')}><BarChart3 size={17} /> Painel</button></nav>
        <button className="text-button" onClick={onExit}><ChevronLeft size={16} /> Área do gestor</button>
      </header>
      {view === 'map' ? <Suspense fallback={<div className="page-loader">Preparando mapa público…</div>}><MapContainer role="citizen" publicCases={publicCases} publicRegions={publicRegions} assessmentRegions={assessmentRegions} onPanel={() => setView('panel')} /></Suspense> : <PublicDashboard items={publicCases} regions={publicRegions} onMap={() => setView('map')} />}
    </div>
  )
}
