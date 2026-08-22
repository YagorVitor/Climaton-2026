import mapboxgl from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import { AlertTriangle, Globe2, LoaderCircle, MapPin, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { MAPBOX_CONFIG, staticMapUrl } from '../../config/mapbox'
import { problemTitle } from '../../format'
import { useGeolocation } from '../../hooks/useGeolocation'
import { useMapbox } from '../../hooks/useMapbox'
import { formatCoordinates, isBrazilCoordinate } from '../../utils/coordinates'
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

function benchmarkMarkerElement() {
  const element = document.createElement('button')
  element.type = 'button'
  element.className = 'territory-marker territory-marker--purple'
  element.textContent = '◆'
  element.setAttribute('aria-label', 'Caso benchmark institucional aprovado')
  return element
}

function benchmarkCoordinates(item) {
  const coordinates = item?.position?.coordinates
  return isBrazilCoordinate(coordinates) ? coordinates : null
}

function publicRegionMarkerElement(region) {
  const tone = region.high_priority_count > 0
    ? 'red'
    : region.medium_priority_count > 0 ? 'yellow' : 'green'
  return priorityMarkerElement(tone, region.ranked_problem_count)
}

function assessmentMarkerElement(region) {
  const element = document.createElement('button')
  element.type = 'button'
  element.className = 'territory-marker territory-marker--coverage'
  element.textContent = String(region.evaluated_count)
  element.setAttribute('aria-label', `${region.region_name}: ${region.evaluated_count} itens avaliados`)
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
  publicRegions = [],
  assessmentRegions = [],
  regionalContext = null,
  onOpenProblem,
  onPanel,
  jurisdiction: explicitJurisdiction,
  role = 'manager',
}) {
  const containerRef = useRef(null)
  const territoryMarkerRef = useRef(null)
  const benchmarkMarkersRef = useRef([])
  const publicRegionMarkersRef = useRef([])
  const assessmentMarkersRef = useRef([])
  const [query, setQuery] = useState('')
  const [axis, setAxis] = useState('all')
  const [layers, setLayers] = useState({ priorities: true })
  const [mapScope, setMapScope] = useState(role === 'citizen' ? 'brazil' : 'local')
  const { mapRef, ready, error: mapError, flyTo, fitBounds, reload } = useMapbox(containerRef)
  const geolocation = useGeolocation({ auto: true })
  const jurisdiction = explicitJurisdiction || problems[0]?.jurisdiction || null
  const regionLabel = regionalContext?.scope?.region_name || jurisdiction?.city || 'Brasil'
  const geometry = regionalContext?.geometry || null
  const territoryCoordinates = geometry?.centroid?.coordinates || null
  const territoryBounds = geometry?.bounding_box?.coordinates || null
  const regionalCluster = regionalContext?.priority_clusters?.[0] || null
  const publicProblems = useMemo(() => publicRegions.flatMap((region) => region.items.map((item) => ({
    ...item,
    public_region_id: region.id,
    jurisdiction: {
      entity_name: region.region_name,
      entity_type: region.region_type,
      city: region.city,
      state: region.state_code,
    },
  }))), [publicRegions])
  const selectedPublicRegion = useMemo(
    () => publicRegions.find((region) => region.id === mapScope) || null,
    [mapScope, publicRegions],
  )
  const selectedAssessmentRegion = useMemo(() => {
    if (!mapScope.startsWith('assessment:')) return null
    const entityId = mapScope.slice('assessment:'.length)
    return assessmentRegions.find((region) => region.id === entityId) || null
  }, [assessmentRegions, mapScope])
  const activeProblems = useMemo(() => {
    if (role === 'manager' && mapScope === 'local') return problems
    if (selectedAssessmentRegion) return []
    if (selectedPublicRegion) {
      return publicProblems.filter((problem) => problem.public_region_id === selectedPublicRegion.id)
    }
    return publicProblems
  }, [mapScope, problems, publicProblems, role, selectedAssessmentRegion, selectedPublicRegion])
  const publicScopeActive = role === 'citizen' || mapScope !== 'local'
  const visiblePublicRegions = useMemo(() => publicRegions.filter((region) => (
    region.id !== regionalContext?.prioritization_run_id
    && isBrazilCoordinate(region.geometry?.centroid?.coordinates)
  )), [publicRegions, regionalContext?.prioritization_run_id])
  const rankedEntityIds = useMemo(
    () => new Set(publicRegions.map((region) => region.entity_id)),
    [publicRegions],
  )
  const visibleAssessmentRegions = useMemo(() => assessmentRegions.filter((region) => (
    !rankedEntityIds.has(region.id) && isBrazilCoordinate(region.geometry?.centroid?.coordinates)
  )), [assessmentRegions, rankedEntityIds])
  const activeAssessmentRegions = useMemo(() => {
    if (selectedAssessmentRegion) return [selectedAssessmentRegion]
    if (mapScope === 'brazil' || role === 'citizen') return assessmentRegions
    return []
  }, [assessmentRegions, mapScope, role, selectedAssessmentRegion])
  const visiblePointCount = layers.priorities
    ? visiblePublicRegions.length + visibleAssessmentRegions.length
      + (territoryCoordinates && regionalCluster ? 1 : 0)
    : 0

  const axes = useMemo(
    () => [...new Set(activeProblems.map((item) => item.axis_name).filter(Boolean))].sort(),
    [activeProblems],
  )
  const filteredProblems = useMemo(() => activeProblems.filter((item) => (
    (axis === 'all' || item.axis_name === axis)
    && (!query || problemTitle(item).toLocaleLowerCase('pt-BR').includes(query.toLocaleLowerCase('pt-BR')))
  )), [activeProblems, axis, query])
  const filteredAssessmentRegions = useMemo(() => activeAssessmentRegions.filter((region) => (
    !query || `${region.region_name} ${region.state_code}`.toLocaleLowerCase('pt-BR').includes(query.toLocaleLowerCase('pt-BR'))
  )), [activeAssessmentRegions, query])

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
    benchmarkMarkersRef.current.forEach((marker) => marker.remove())
    benchmarkMarkersRef.current = []
    const map = mapRef.current
    if (!ready || !map) return undefined
    const markers = publicCases.flatMap((item) => {
      const coordinates = benchmarkCoordinates(item)
      if (!coordinates) return []
      const marker = new mapboxgl.Marker({
        element: benchmarkMarkerElement(),
        anchor: 'bottom',
      })
        .setLngLat(coordinates)
        .setPopup(new mapboxgl.Popup({ offset: 24, maxWidth: '310px' }).setDOMContent(popupElement({
          eyebrow: 'Benchmark aprovado',
          title: `${item.jurisdiction_city} · ${item.jurisdiction_state}`,
          description: item.public_summary,
        })))
        .addTo(map)
      return [marker]
    })
    benchmarkMarkersRef.current = markers
    return () => {
      markers.forEach((marker) => marker.remove())
      if (benchmarkMarkersRef.current === markers) benchmarkMarkersRef.current = []
    }
  }, [mapRef, publicCases, ready])

  useEffect(() => {
    publicRegionMarkersRef.current.forEach((marker) => marker.remove())
    publicRegionMarkersRef.current = []
    const map = mapRef.current
    if (!ready || !map || !layers.priorities) return undefined
    const markers = visiblePublicRegions.map((region) => {
      const coordinates = region.geometry.centroid.coordinates
      return new mapboxgl.Marker({
        element: publicRegionMarkerElement(region),
        anchor: 'bottom',
      })
        .setLngLat(coordinates)
        .setPopup(new mapboxgl.Popup({ offset: 26, maxWidth: '320px' }).setDOMContent(popupElement({
          eyebrow: `Prioridades públicas · ${region.sector}`,
          title: `${region.region_name} · ${region.state_code}`,
          description: `${region.ranked_problem_count} problemas classificados. O top 3 público desta região já está carregado no mapa.`,
          actionLabel: 'Ver top 3 desta região',
          onAction: () => {
            setMapScope(region.id)
            setAxis('all')
            setQuery('')
          },
        })))
        .addTo(map)
    })
    publicRegionMarkersRef.current = markers
    return () => {
      markers.forEach((marker) => marker.remove())
      if (publicRegionMarkersRef.current === markers) publicRegionMarkersRef.current = []
    }
  }, [layers.priorities, mapRef, ready, visiblePublicRegions])

  useEffect(() => {
    assessmentMarkersRef.current.forEach((marker) => marker.remove())
    assessmentMarkersRef.current = []
    const map = mapRef.current
    if (!ready || !map || !layers.priorities) return undefined
    const markers = visibleAssessmentRegions.map((region) => {
      const coordinates = region.geometry.centroid.coordinates
      const counts = region.maturity_counts || {}
      return new mapboxgl.Marker({
        element: assessmentMarkerElement(region),
        anchor: 'bottom',
      })
        .setLngLat(coordinates)
        .setPopup(new mapboxgl.Popup({ offset: 26, maxWidth: '330px' }).setDOMContent(popupElement({
          eyebrow: 'Base ClimatonBrasil · maturidade',
          title: `${region.region_name} · ${region.state_code}`,
          description: `${region.evaluated_count}/${region.item_count} itens avaliados. Sem progresso: ${counts.SEM_PROGRESSO || 0}; inicial: ${counts.INICIAL || 0}; intermediário: ${counts.INTERMEDIARIO || 0}; avançado: ${counts.AVANCADO || 0}.`,
          actionLabel: 'Ver dados desta região',
          onAction: () => {
            setMapScope(`assessment:${region.id}`)
            setAxis('all')
            setQuery('')
          },
        })))
        .addTo(map)
    })
    assessmentMarkersRef.current = markers
    return () => {
      markers.forEach((marker) => marker.remove())
      if (assessmentMarkersRef.current === markers) assessmentMarkersRef.current = []
    }
  }, [layers.priorities, mapRef, ready, visibleAssessmentRegions])

  useEffect(() => {
    if (!ready || !geolocation.coords) return
    flyTo([geolocation.coords.longitude, geolocation.coords.latitude], 11)
  }, [flyTo, geolocation.coords, ready])

  const feedback = mapError || geolocation.error
  const locate = () => geolocation.requestLocation()
  const toggleLayer = (name) => setLayers((current) => ({ ...current, [name]: !current[name] }))
  const returnToTerritory = () => {
    setMapScope('local')
    setAxis('all')
    setQuery('')
    if (territoryBounds) fitBounds(territoryBounds)
    else if (territoryCoordinates) flyTo(territoryCoordinates, 7.5)
  }
  const showBrazil = () => {
    setMapScope('brazil')
    setAxis('all')
    setQuery('')
    fitBounds([
      MAPBOX_CONFIG.brazilBounds[0][0],
      MAPBOX_CONFIG.brazilBounds[0][1],
      MAPBOX_CONFIG.brazilBounds[1][0],
      MAPBOX_CONFIG.brazilBounds[1][1],
    ])
  }
  const selectAssessmentRegion = (region) => {
    setMapScope(`assessment:${region.id}`)
    setAxis('all')
    setQuery('')
    flyTo(region.geometry.centroid.coordinates, region.region_type === 'Estado' ? 4.5 : 8)
  }
  const fallbackMap = staticMapUrl(
    territoryCoordinates || undefined,
    territoryCoordinates ? 6 : undefined,
  )

  return (
    <main className="webgis-map relative overflow-hidden bg-forest-950">
      {fallbackMap && <img className="absolute inset-0 z-0 h-full w-full object-cover" src={fallbackMap} alt="" aria-hidden="true" />}
      <div ref={containerRef} className="absolute inset-0 z-[1]" role="region" aria-label="Globo climático 3D com contexto regional do gestor" />
      {mapError && fallbackMap && <img className="absolute inset-0 z-[2] h-full w-full object-cover" src={fallbackMap} alt="Mapa estático de contingência" />}
      {!ready && !mapError && <div className="map-status" role="status"><LoaderCircle className="animate-spin" size={16} /> Preparando globo e camadas regionais…</div>}
      {feedback && <div className="map-feedback" role="alert"><AlertTriangle size={15} /> <span>{feedback}</span>{mapError && <button type="button" onClick={reload}>Recarregar mapa</button>}</div>}

      <LayersPanel
        problems={filteredProblems}
        assessmentRegions={filteredAssessmentRegions}
        query={query}
        onQuery={setQuery}
        axis={axis}
        onAxis={setAxis}
        axes={axes}
        layers={layers}
        onLayer={toggleLayer}
        onOpen={publicScopeActive ? undefined : onOpenProblem}
        onSelectRegion={selectAssessmentRegion}
        onPanel={onPanel}
        role={role}
        scopeLabel={selectedPublicRegion
          ? `${selectedPublicRegion.region_name}/${selectedPublicRegion.state_code}`
          : selectedAssessmentRegion
            ? `${selectedAssessmentRegion.region_name}/${selectedAssessmentRegion.state_code}`
            : mapScope === 'brazil' ? 'Brasil' : regionLabel}
        publicScope={publicScopeActive}
        pointCount={visiblePointCount}
        benchmarkCount={publicCases.length}
      />
      <MapControls
        locating={geolocation.loading}
        onLocate={locate}
        hasTerritory={Boolean(territoryCoordinates)}
        onTerritory={returnToTerritory}
        onBrazil={showBrazil}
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
        <span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-full bg-teal-700" /> Base climática</span>
      </div>
      <div className="map-region-status absolute bottom-4 left-1/2 z-20 hidden max-w-md -translate-x-1/2 items-center gap-3 rounded-xl border border-white/70 bg-white/95 px-4 py-3 shadow-soft backdrop-blur sm:flex">
        {territoryCoordinates ? <MapPin className="text-mint-600" size={18} /> : <Globe2 className="text-mint-600" size={18} />}
        <div className="grid gap-0.5">
          <strong className="text-[11px] text-ink">{mapScope === 'local' && territoryCoordinates
            ? `${regionLabel}/${regionalContext.scope.state_code}`
            : selectedPublicRegion
              ? `${selectedPublicRegion.region_name}/${selectedPublicRegion.state_code}`
              : selectedAssessmentRegion
                ? `${selectedAssessmentRegion.region_name}/${selectedAssessmentRegion.state_code}`
                : `Brasil · ${assessmentRegions.length} região(ões) na base`}</strong>
          <span className="text-[9px] text-slate-500">{mapScope === 'local' && territoryCoordinates
            ? `${formatCoordinates(territoryCoordinates)} · agregado regional, não endereço`
            : selectedPublicRegion
              ? `${selectedPublicRegion.ranked_problem_count} problemas · top 3 público carregado`
              : selectedAssessmentRegion
                ? `${selectedAssessmentRegion.evaluated_count}/${selectedAssessmentRegion.item_count} itens avaliados na base climática`
                : assessmentRegions.length
                ? `${visiblePointCount} agregado(s) territorial(is) georreferenciado(s)`
                : 'Nenhuma região pública georreferenciada disponível'}</span>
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
