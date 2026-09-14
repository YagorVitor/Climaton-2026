import { ArrowRight, ChevronDown, Layers3, Search, SlidersHorizontal } from '../common/Icons'
import { priorityMeta, problemTitle, score } from '../../format'

export default function LayersPanel({
  problems,
  assessmentRegions = [],
  query,
  onQuery,
  axis,
  onAxis,
  axes,
  layers,
  onLayer,
  onOpen,
  onSelectRegion,
  onPanel,
  role,
  scopeLabel,
  publicScope = false,
  pointCount = 0,
  benchmarkCount = 0,
  positionedBenchmarkCount = 0,
}) {
  return (
    <aside className="map-layer-interface absolute inset-0 z-20 pointer-events-none">
      <div className="map-search pointer-events-auto absolute left-1/2 top-3 flex h-11 w-[min(420px,calc(100%-7rem))] -translate-x-1/2 items-center gap-2 rounded-xl border border-black/10 bg-white px-3.5 text-slate-500 shadow-soft sm:top-4">
        <Search size={17} />
        <input className="min-w-0 flex-1 border-0 bg-transparent text-sm text-ink outline-none" value={query} onChange={(event) => onQuery(event.target.value)} placeholder="Buscar região ou prioridade" aria-label="Buscar região ou prioridade climática" />
      </div>
      <details open={query ? true : undefined} className="map-layer-details pointer-events-auto absolute bottom-3 left-3 sm:bottom-4 sm:left-4">
        <summary className="flex h-11 list-none items-center gap-2 rounded-xl border border-black/10 bg-white px-3.5 text-sm font-bold text-forest-950 shadow-soft transition hover:bg-mint-50">
          <Layers3 size={17} /> Camadas
          <span className="rounded-md bg-forest-900 px-1.5 py-0.5 text-[10px] text-white">{pointCount}</span>
          <ChevronDown size={15} className="details-chevron transition" />
        </summary>
        <div className="glass-panel absolute bottom-14 left-0 flex max-h-[min(590px,calc(100vh-160px))] w-[min(310px,calc(100vw-1.5rem))] flex-col rounded-2xl p-4">
          <div className="flex items-start justify-between gap-3">
            <div><span className="eyebrow">{publicScope ? 'Visão pública' : 'Jurisdição atual'}</span><h2 className="mt-1 font-display text-base font-bold text-forest-950">{scopeLabel || 'Camadas do mapa'}</h2></div>
            <SlidersHorizontal className="text-mint-600" size={18} />
          </div>
          {axes.length > 0 && (
            <select className="mt-4 h-10 rounded-xl border border-slate-200 bg-slate-50 px-3 text-xs font-bold text-ink" value={axis} onChange={(event) => onAxis(event.target.value)} aria-label="Filtrar prioridades por eixo">
              <option value="all">Todos os eixos</option>
              {axes.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          )}
          <div className="mt-3 grid grid-cols-1 gap-2">
            <label className="layer-toggle"><input type="checkbox" checked={layers.priorities} onChange={() => onLayer('priorities')} /><span className="bg-red-500" /> Prioridades</label>
          </div>
          <label className="layer-toggle mt-2"><input type="checkbox" checked={layers.benchmarks} onChange={() => onLayer('benchmarks')} /><span className="bg-violet-500" /> Benchmarks aprovados</label>
          {benchmarkCount > 0 && <p className="mt-3 rounded-xl bg-violet-50 p-3 text-[10px] leading-4 text-violet-700">{positionedBenchmarkCount} de {benchmarkCount} casos possuem posição regional no mapa. Os demais continuam disponíveis no painel completo.</p>}
          <div className="mt-3 min-h-0 flex-1 overflow-y-auto pr-1">
            {assessmentRegions.map((region) => (
              <button type="button" className="group grid w-full grid-cols-[32px_1fr_18px] items-center gap-2 border-b border-slate-100 py-3 text-left" key={`assessment:${region.id}`} onClick={() => onSelectRegion?.(region)} aria-label={`Ver dados climáticos de ${region.region_name}`}>
                <span className="map-rank map-rank--coverage">{region.evaluated_count}</span>
                <span className="min-w-0"><strong className="block truncate text-[11px] text-ink">{region.region_name}/{region.state_code}</strong><small className="text-[9px] text-slate-500">{region.evaluated_count}/{region.item_count} itens · maturidade climática</small></span>
                <ArrowRight className="transition-transform group-hover:translate-x-0.5" size={15} />
              </button>
            ))}
            {problems.slice(0, 8).map((problem) => {
              const tone = (priorityMeta[problem.priority_band] || priorityMeta.GREEN).tone
              return (
                <button type="button" className="group grid w-full grid-cols-[32px_1fr_18px] items-center gap-2 border-b border-slate-100 py-3 text-left disabled:cursor-default" key={`${problem.public_region_id || 'local'}:${problem.id}`} onClick={() => onOpen?.(problem)} disabled={!onOpen} aria-label={onOpen ? `Abrir prioridade ${problem.rank}: ${problemTitle(problem)}` : `Prioridade pública ${problem.rank}: ${problemTitle(problem)}`}>
                  <span className={`map-rank map-rank--${tone}`}>{problem.rank}</span>
                  <span className="min-w-0"><strong className="block truncate text-[11px] text-ink">{problemTitle(problem)}</strong><small className="text-[9px] text-slate-500">{score(problem.priority_score)} pontos · {problem.axis_name}</small></span>
                  {onOpen && <ArrowRight className="transition-transform group-hover:translate-x-0.5" size={15} />}
                </button>
              )
            })}
            {!problems.length && !assessmentRegions.length && <p className="rounded-xl bg-slate-50 p-4 text-xs leading-relaxed text-slate-500">Nenhum dado público georreferenciado está disponível neste escopo.</p>}
          </div>
          {onPanel && <button type="button" className="mt-3 flex min-h-10 items-center justify-center gap-2 rounded-xl bg-forest-950 px-4 text-xs font-extrabold text-white" onClick={onPanel}><Layers3 size={16} /> Abrir painel completo</button>}
        </div>
      </details>
    </aside>
  )
}
