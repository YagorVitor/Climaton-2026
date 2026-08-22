import mapboxgl from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import { AlertTriangle, Globe2, LoaderCircle, MapPin, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { staticMapUrl } from '../../config/mapbox'
import { problemTitle } from '../../format'
import { useGeolocation } from '../../hooks/useGeolocation'
import { useMapbox } from '../../hooks/useMapbox'
import { formatCoordinates } from '../../utils/coordinates'
import LayersPanel from './LayersPanel'
import MapControls from './MapControls'
import RegionalMetricsPanel from './RegionalMetricsPanel'
import UserMarker from './UserMarker'

const BOUNDARY_SOURCE_ID = 'manager-regional-boundary'
const BOUNDARY_GLOW_LAYER_ID = 'manager-regional-boundary-glow'
const BOUNDARY_LINE_LAYER_ID = 'manager-regional-boundary-line'
const BOUNDARY_FILL_LAYER_ID = 'manager-regional-boundary-fill'

function popupElement({ eyebrow, title, description, actionLabel, onAction }) {
  const root = document.createElement('div')
  root.className = 'map-popup'
  const kind = document.createElement('span')
  kind.textContent = eyebrow
  const heading = document.createElement('strong')
  heading.textContent = title
  const copy = document.createElement('p')
  copy.textContent = description
  root.append(kind, heading, copy)
  if (actionLabel && onAction) {
    const action = document.createElement('button')
    action.type = 'button'
    action.textContent = actionLabel
    action.addEventListener('click', onAction, { once: true })
    root.append(action)
  }
  return root
}

function priorityMarkerElement(tone, count) {
  const element = document.createElement('button')
  element.type = 'button'
  element.className = `territory-marker territory-marker--${tone}`
  element.textContent = String(count)
  element.setAttribute('aria-label', `${count} problemas classificados no agregado regional`)
  return element
}

function removeBoundary(map) {
  if (!map?.getStyle()) return
  ;[BOUNDARY_LINE_LAYER_ID, BOUNDARY_GLOW_LAYER_ID, BOUNDARY_FILL_LAYER_ID].forEach((id) => {
    if (map.getLayer(id)) map.removeLayer(id)
  })
  if (map.getSource(BOUNDARY_SOURCE_ID)) map.removeSource(BOUNDARY_SOURCE_ID)
}

export default function MapContainer({
  problems = [],
  publicCases = [],
  regionalContext = null,
  onOpenProblem,
  onPanel,
  jurisdiction: explicitJurisdiction,
  role = 'manager',
}) {
  const containerRef = useRef(null)
  const territoryMarkerRef = useRef(null)
  const [query, setQuery] = useState('')
  const [axis, setAxis] = useState('all')
  const [layers, setLayers] = useState({ priorities: true })
  const { mapRef, ready, error: mapError, flyTo, fitBounds } = useMapbox(containerRef)
  const geolocation = useGeolocation({ auto: role !== 'manager' })
  const jurisdiction = explicitJurisdiction || problems[0]?.jurisdiction || null
  const regionLabel = regionalContext?.scope?.region_name || jurisdiction?.city || 'Brasil'
  const geometry = regionalContext?.geometry || null
  const territoryCoordinates = geometry?.centroid?.coordinates || null
  const territoryBounds = geometry?.bounding_box?.coordinates || null
  const regionalCluster = regionalContext?.priority_clusters?.[0] || null
  const visiblePointCount = territoryCoordinates && regionalCluster && layers.priorities ? 1 : 0

  const axes = useMemo(
    () => [...new Set(problems.map((item) => item.axis_name).filter(Boolean))].sort(),
    [problems],
  )
  const filteredProblems = useMemo(() => problems.filter((item) => (
    (axis === 'all' || item.axis_name === axis)
    && (!query || problemTitle(item).toLocaleLowerCase('pt-BR').includes(query.toLocaleLowerCase('pt-BR')))
  )), [axis, problems, query])

  useEffect(() => {
    if (!ready || !territoryCoordinates) return
    if (territoryBounds) fitBounds(territoryBounds)
    else flyTo(territoryCoordinates, role === 'manager' ? 7.5 : 6.5)
  }, [fitBounds, flyTo, ready, role, territoryBounds, territoryCoordinates])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return undefined
    removeBoundary(map)
    if (!geometry?.boundary) return undefined
    map.addSource(BOUNDARY_SOURCE_ID, {
      type: 'geojson',
      data: {
        type: 'Feature',
        properties: {
          region_id: regionalContext.scope.region_id,
          source_id: geometry.source_id,
          source_version: geometry.source_version,
        },
        geometry: geometry.boundary,
      },
    })
    map.addLayer({
      id: BOUNDARY_FILL_LAYER_ID,
      type: 'fill',
      source: BOUNDARY_SOURCE_ID,
      paint: { 'fill-color': '#2fb67c', 'fill-opacity': 0.12 },
    })
    map.addLayer({
      id: BOUNDARY_GLOW_LAYER_ID,
      type: 'line',
      source: BOUNDARY_SOURCE_ID,
      paint: { 'line-color': '#87d7ae', 'line-width': 8, 'line-opacity': 0.24, 'line-blur': 4 },
    })
    map.addLayer({
      id: BOUNDARY_LINE_LAYER_ID,
      type: 'line',
      source: BOUNDARY_SOURCE_ID,
      paint: { 'line-color': '#185046', 'line-width': 2.2, 'line-opacity': 0.9 },
    })
    return () => removeBoundary(map)
  }, [geometry, mapRef, ready, regionalContext?.scope.region_id])

  useEffect(() => {
    territoryMarkerRef.current?.remove()
    territoryMarkerRef.current = null
    if (!ready || !layers.priorities || !territoryCoordinates || !regionalCluster) return undefined
    const primary = filteredProblems[0]
    const tone = regionalCluster.high_priority_count > 0
      ? 'red'
      : regionalCluster.medium_priority_count > 0 ? 'yellow' : 'green'
    const marker = new mapboxgl.Marker({
      element: priorityMarkerElement(tone, regionalCluster.ranked_problem_count),
      anchor: 'bottom',
    })
      .setLngLat(territoryCoordinates)
      .setPopup(new mapboxgl.Popup({ offset: 26, maxWidth: '310px' }).setDOMContent(popupElement({
        eyebrow: 'Agregado regional versionado',
        title: `${regionalContext.scope.region_name} · ${regionalContext.scope.state_code}`,
        description: `${regionalCluster.ranked_problem_count} problemas classificados no território. Não representa a posição física de cada problema.`,
        actionLabel: primary ? 'Abrir prioridade principal' : null,
        onAction: primary ? () => onOpenProblem?.(primary) : null,
      })))
      .addTo(mapRef.current)
    territoryMarkerRef.current = marker
    return () => {
      marker.remove()
      if (territoryMarkerRef.current === marker) territoryMarkerRef.current = null
    }
  }, [filteredProblems, layers.priorities, mapRef, onOpenProblem, ready, regionalCluster, regionalContext, territoryCoordinates])

  useEffect(() => {
    if (!ready || !geolocation.coords) return
    flyTo([geolocation.coords.longitude, geolocation.coords.latitude], 11)
  }, [flyTo, geolocation.coords, ready])

  const feedback = mapError || geolocation.error
  const locate = () => geolocation.requestLocation()
  const toggleLayer = (name) => setLayers((current) => ({ ...current, [name]: !current[name] }))
  const returnToTerritory = () => {
    if (territoryBounds) fitBounds(territoryBounds)
    else if (territoryCoordinates) flyTo(territoryCoordinates, 7.5)
  }
  const fallbackMap = staticMapUrl(
    territoryCoordinates || undefined,
    territoryCoordinates ? 6 : undefined,
  )

  return (
    <main className="webgis-map relative overflow-hidden bg-forest-950">
      {fallbackMap && <img className="absolute inset-0 z-0 h-full w-full object-cover" src={fallbackMap} alt="" aria-hidden="true" />}
      <div ref={containerRef} className="absolute inset-0 z-[1]" role="region" aria-label="Globo climático 3D com contexto regional do gestor" />
      {!ready && !mapError && <div className="map-status" role="status"><LoaderCircle className="animate-spin" size={16} /> Preparando globo e camadas regionais…</div>}
      {feedback && <div className="map-feedback" role="alert"><AlertTriangle size={15} /> {feedback}</div>}

      <LayersPanel
        problems={filteredProblems}
        query={query}
        onQuery={setQuery}
        axis={axis}
        onAxis={setAxis}
        axes={axes}
        layers={layers}
        onLayer={toggleLayer}
        onOpen={onOpenProblem}
        onPanel={onPanel}
        role={role}
        pointCount={visiblePointCount}
        benchmarkCount={publicCases.length}
      />
      <MapControls
        locating={geolocation.loading}
        onLocate={locate}
        hasTerritory={Boolean(territoryCoordinates)}
        onTerritory={returnToTerritory}
        onPanel={onPanel}
      />
      <RegionalMetricsPanel context={regionalContext} />
      <div className="map-point-counter absolute left-3 top-16 z-20 rounded-xl border border-white/60 bg-white/90 px-3 py-2 shadow-soft backdrop-blur sm:left-4 sm:top-4" aria-live="polite">
        <p className="text-[10px] font-bold uppercase tracking-widest text-slate-500">Agregados visíveis</p>
        <p className="mt-0.5 font-display text-lg font-extrabold text-forest-950">{visiblePointCount}</p>
      </div>
      <div className="map-legend absolute right-16 top-4 z-20 hidden items-center gap-3 rounded-xl border border-white/70 bg-white/95 px-4 py-3 text-[10px] font-bold shadow-soft backdrop-blur sm:flex" aria-label="Legenda de prioridades">
        <span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-full bg-red-500" /> Alta</span>
        <span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-full bg-amber-400" /> Média</span>
        <span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-full bg-emerald-500" /> Menor</span>
      </div>
      <div className="map-region-status absolute bottom-4 left-1/2 z-20 hidden max-w-md -translate-x-1/2 items-center gap-3 rounded-xl border border-white/70 bg-white/95 px-4 py-3 shadow-soft backdrop-blur sm:flex">
        {territoryCoordinates ? <MapPin className="text-mint-600" size={18} /> : <Globe2 className="text-mint-600" size={18} />}
        <div className="grid gap-0.5">
          <strong className="text-[11px] text-ink">{territoryCoordinates ? `${regionLabel}/${regionalContext.scope.state_code}` : `${regionLabel} · visão nacional`}</strong>
          <span className="text-[9px] text-slate-500">{territoryCoordinates ? `${formatCoordinates(territoryCoordinates)} · agregado regional, não endereço` : 'Geometria regional ainda não materializada'}</span>
        </div>
        <Sparkles className="text-mint-600" size={16} />
      </div>
      {role === 'manager' && regionalContext?.status === 'PENDING_GEOMETRY' && (
        <div className="map-geometry-pending absolute bottom-20 left-1/2 z-20 w-[min(430px,calc(100%-2rem))] -translate-x-1/2 rounded-2xl border border-amber-100 bg-amber-50/95 p-4 text-center shadow-soft backdrop-blur" role="status">
          <p className="text-sm font-bold text-amber-900">Fronteira regional pendente</p>
          <p className="mt-1 text-xs leading-5 text-amber-800">O backend não recebeu uma geometria versionada para este diagnóstico. Nenhuma posição foi simulada.</p>
        </div>
      )}
      <UserMarker map={ready ? mapRef.current : null} coordinates={geolocation.coords} />
    </main>
  )
}
