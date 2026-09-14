import { BarChart3, Crosshair, Globe2, LocateFixed } from '../common/Icons'

export default function MapControls({ onLocate, onTerritory, onBrazil, onPanel, locating, hasTerritory }) {
  return (
    <div className="absolute right-3 top-16 z-20 overflow-hidden rounded-[14px] border border-black/10 bg-white shadow-soft sm:right-4 sm:top-4">
      <button className="map-control-button" type="button" onClick={onLocate} disabled={locating} title="Usar minha localização" aria-label="Usar minha localização">
        <LocateFixed size={18} className={locating ? 'animate-pulse' : ''} />
      </button>
      {hasTerritory && (
        <button className="map-control-button border-t border-black/5" type="button" onClick={onTerritory} title="Voltar para a jurisdição" aria-label="Voltar para a jurisdição do gestor">
          <Crosshair size={18} />
        </button>
      )}
      <button className="map-control-button border-t border-black/5" type="button" onClick={onBrazil} title="Ver todas as regiões do Brasil" aria-label="Abrir visão geral do Brasil">
        <Globe2 size={18} />
      </button>
      {onPanel && (
        <button className="map-control-button border-t border-black/5 sm:hidden" type="button" onClick={onPanel} title="Abrir painel" aria-label="Abrir painel de prioridades">
          <BarChart3 size={18} />
        </button>
      )}
    </div>
  )
}
