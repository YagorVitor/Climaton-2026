import mapboxgl from 'mapbox-gl'
import 'mapbox-gl/dist/mapbox-gl.css'
import { AlertTriangle, Globe2, LoaderCircle, MapPin, Sparkles } from '../common/Icons'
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
import BenchmarkContact from './BenchmarkContact'
import { api } from '../../api'
import { benchmarkIntroduction, isDemoBenchmark } from '../../utils/benchmarkContact'
import { matchesSearch } from '../../utils/search'
import { benchmarkInScope, regionInScope } from '../../utils/mapScope'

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
    action.addEventListener('click', onAction)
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
  focusedBenchmark = null,
  onDismissBenchmark,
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
  const [contactCase, setContactCase] = useState(focusedBenchmark)
  const [connections, setConnections] = useState([])
  const [connectionStatus, setConnectionStatus] = useState('idle')
  const [connectionAttempt, setConnectionAttempt] = useState(0)
  const topProblemKey = problems.slice(0, 3).map(item => item.id).join(',')
  useEffect(() => {
    if (role !== 'manager' || !topProblemKey) return
    let active = true
    setConnectionStatus('loading'); setConnections([])
    Promise.allSettled(topProblemKey.split(',').map(async (id, index) => {
      const result = await api.similarBenchmarks(id)
      return result.items.map(item => ({ ...item, target_problem_rank: index + 1 }))
    })).then(results => {
      if (!active) return
      setConnections(results.flatMap(result => result.status === 'fulfilled' ? result.value : []))
      setConnectionStatus(results.some(result => result.status === 'rejected') ? 'error' : 'ready')
    })
    return () => { active = false }
  }, [role, topProblemKey, connectionAttempt])
  useEffect(() => { setContactCase(focusedBenchmark) }, [focusedBenchmark])
  useEffect(() => { if (contactCase) document.getElementById('benchmark-contact')?.focus({ preventScroll: true }) }, [contactCase])
  const containerRef = useRef(null)
  const territoryMarkerRef = useRef(null)
  const benchmarkMarkersRef = useRef([])
  const publicRegionMarkersRef = useRef([])
  const assessmentMarkersRef = useRef([])
  const [query, setQuery] = useState('')
  const [axis, setAxis] = useState('all')
  const [layers, setLayers] = useState({ priorities: true, benchmarks: true })
  const [mapScope, setMapScope] = useState(focusedBenchmark || role === 'citizen' || !regionalContext?.geometry ? 'brazil' : 'local')
  const { mapRef, ready, error: mapError, flyTo, fitBounds, reload } = useMapbox(containerRef)
  const geolocation = useGeolocation({ auto: false })
  const jurisdiction = explicitJurisdiction || problems[0]?.jurisdiction || null
  const regionLabel = regionalContext?.scope?.region_name || jurisdiction?.city || 'Brasil'
  const territoryCoordinates = regionalContext?.geometry?.centroid?.coordinates || null
  const territoryBounds = regionalContext?.geometry?.bounding_box?.coordinates || null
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
  const selectedRegion = mapScope === 'local' ? regionalContext?.scope : selectedPublicRegion || selectedAssessmentRegion
  const geometry = mapScope === 'local' ? regionalContext?.geometry : selectedRegion?.geometry
  const activeCoordinates = geometry?.centroid?.coordinates
  const activeBounds = geometry?.bounding_box?.coordinates
  const mapCases = useMemo(() => {
    const cases = new Map(publicCases.map(item => [item.id, item]))
    for (const item of connections) {
      const current = cases.get(item.id)
      if (!current?.similarity_confidence || item.similarity_confidence > current.similarity_confidence) cases.set(item.id, { ...current, ...item })
    }
    if (focusedBenchmark) cases.set(focusedBenchmark.id, { ...cases.get(focusedBenchmark.id), ...focusedBenchmark })
    return [...cases.values()]
  }, [publicCases, connections, focusedBenchmark])
  const filteredBenchmarks = useMemo(() => mapCases.filter((item) => (
    benchmarkInScope(item, mapScope, selectedRegion, query, axis)
  )), [mapCases, mapScope, selectedRegion, query, axis])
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
    regionInScope(mapScope, region.id)
    && (mapScope !== 'brazil' || region.id !== regionalContext?.prioritization_run_id || !regionalCluster)
    && isBrazilCoordinate(region.geometry?.centroid?.coordinates)
    && (matchesSearch(`${region.region_name} ${region.state_code}`, query) || region.items.some((item) => matchesSearch(problemTitle(item), query)))
    && (axis === 'all' || region.items.some((item) => item.axis_name === axis))
  )), [axis, query, mapScope, publicRegions, regionalCluster, regionalContext?.prioritization_run_id])
  const rankedEntityIds = useMemo(
    () => new Set(publicRegions.map((region) => region.entity_id)),
    [publicRegions],
  )
  const visibleAssessmentRegions = useMemo(() => assessmentRegions.filter((region) => (
    regionInScope(mapScope, `assessment:${region.id}`)
    && (selectedAssessmentRegion?.id === region.id || !rankedEntityIds.has(region.id))
    && isBrazilCoordinate(region.geometry?.centroid?.coordinates)
    && matchesSearch(`${region.region_name} ${region.state_code}`, query)
    && axis === 'all'
  )), [assessmentRegions, axis, query, mapScope, rankedEntityIds, selectedAssessmentRegion])
  const activeAssessmentRegions = useMemo(() => {
    if (selectedAssessmentRegion) return [selectedAssessmentRegion]
    if (mapScope === 'brazil') return assessmentRegions
    return []
  }, [assessmentRegions, mapScope, selectedAssessmentRegion])
  const showTerritoryMarker = (mapScope === 'local' || mapScope === 'brazil')
    && isBrazilCoordinate(territoryCoordinates) && Boolean(regionalCluster)
    && (axis === 'all' || problems.some((item) => item.axis_name === axis))
    && (matchesSearch(`${regionLabel} ${regionalContext?.scope?.state_code}`, query)
      || problems.some((item) => matchesSearch(problemTitle(item), query)))
  const visiblePointCount = layers.priorities
    ? visiblePublicRegions.length + visibleAssessmentRegions.length
      + (showTerritoryMarker ? 1 : 0)
    : 0

  const axes = useMemo(
    () => [...new Set(activeProblems.map((item) => item.axis_name).filter(Boolean))].sort(),
    [activeProblems],
  )
  const filteredProblems = useMemo(() => activeProblems.filter((item) => (
    (axis === 'all' || item.axis_name === axis)
    && matchesSearch(`${problemTitle(item)} ${item.jurisdiction?.city} ${item.jurisdiction?.state}`, query)
  )), [activeProblems, axis, query])
  const filteredAssessmentRegions = useMemo(() => activeAssessmentRegions.filter((region) => (
    matchesSearch(`${region.region_name} ${region.state_code}`, query) && axis === 'all'
  )), [activeAssessmentRegions, axis, query])

  useEffect(() => {
    if (!focusedBenchmark) return
    setMapScope('brazil'); setAxis('all'); setQuery('')
    setLayers(current => ({ ...current, benchmarks: true }))
  }, [focusedBenchmark])

  useEffect(() => {
    if (!ready) return
    if (mapScope === 'brazil' && benchmarkCoordinates(focusedBenchmark)) flyTo(benchmarkCoordinates(focusedBenchmark), 8)
    else if (mapScope === 'brazil') fitBounds(MAPBOX_CONFIG.brazilBounds.flat())
    else if (activeBounds) fitBounds(activeBounds)
    else if (activeCoordinates) flyTo(activeCoordinates, 7.5)
  }, [fitBounds, flyTo, ready, mapScope, activeBounds, activeCoordinates, focusedBenchmark])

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
          region_id: selectedRegion?.region_id || selectedRegion?.id,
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
  }, [geometry, mapRef, ready, selectedRegion])

  useEffect(() => {
    territoryMarkerRef.current?.remove()
    territoryMarkerRef.current = null
    if (!ready || !layers.priorities || !showTerritoryMarker) return undefined
    const primary = problems[0]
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
  }, [problems, layers.priorities, mapRef, onOpenProblem, ready, regionalCluster, regionalContext, territoryCoordinates, showTerritoryMarker])

  useEffect(() => {
    benchmarkMarkersRef.current.forEach((marker) => marker.remove())
    benchmarkMarkersRef.current = []
    const map = mapRef.current
    if (!ready || !map || !layers.benchmarks) return undefined
    const markers = filteredBenchmarks.flatMap((item) => {
      const coordinates = benchmarkCoordinates(item)
      if (!coordinates) return []
      const marker = new mapboxgl.Marker({
        element: benchmarkMarkerElement(), offset: [22, 0],
        anchor: 'bottom',
      })
        .setLngLat(coordinates)
        .setPopup(new mapboxgl.Popup({ offset: 24, maxWidth: '310px' }).setDOMContent(popupElement({
          eyebrow: `${item.jurisdiction_city}/${item.jurisdiction_state}${isDemoBenchmark(item) ? ' · Demonstração' : ''}`,
          title: item.case_title || item.public_summary,
          description: benchmarkIntroduction(item),
          actionLabel: item.institutional_contact_email ? 'Entrar em contato' : null,
          onAction: item.institutional_contact_email ? () => setContactCase(item) : null,
        })))
        .addTo(map)
      if (item.id === focusedBenchmark?.id) marker.togglePopup()
      return [marker]
    })
    benchmarkMarkersRef.current = markers
    return () => {
      markers.forEach((marker) => marker.remove())
      if (benchmarkMarkersRef.current === markers) benchmarkMarkersRef.current = []
    }
  }, [layers.benchmarks, mapRef, filteredBenchmarks, ready, focusedBenchmark])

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
  }
  const fallbackMap = staticMapUrl(
    isBrazilCoordinate(activeCoordinates) ? activeCoordinates : undefined,
    isBrazilCoordinate(activeCoordinates) ? 6 : undefined,
  )

  return (
    <main className="webgis-map relative overflow-hidden bg-forest-950">
      {fallbackMap && <img className="absolute inset-0 z-0 h-full w-full object-cover" src={fallbackMap} alt="" aria-hidden="true" />}
      <div ref={containerRef} className="absolute inset-0 z-[1]" role="region" aria-label="Mapa climático com dados regionais" />
      {mapError && fallbackMap && <img className="absolute inset-0 z-[2] h-full w-full object-cover" src={fallbackMap} alt="Mapa estático de contingência" />}
      {!ready && !mapError && <div className="map-status" role="status"><LoaderCircle className="animate-spin" size={16} /> Preparando globo e camadas regionais…</div>}
      {feedback && <div className="map-feedback" role="alert"><AlertTriangle size={15} /> <span>{feedback}</span>{mapError && <button type="button" onClick={reload}>Recarregar mapa</button>}</div>}

      {contactCase && <BenchmarkContact item={contactCase} onClose={() => { setContactCase(null); onDismissBenchmark?.() }} />}
      {role === 'manager' && connectionStatus === 'loading' && <div className="map-connections-status" role="status"><LoaderCircle className="spin" size={16} /> Buscando experiências parecidas com suas prioridades…</div>}
      {role === 'manager' && connectionStatus === 'error' && <div className="map-connections-status" role="alert">Algumas conexões não puderam ser verificadas. <button className="text-button" onClick={() => setConnectionAttempt(value => value + 1)}>Tentar novamente</button></div>}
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
        benchmarkCount={filteredBenchmarks.length}
        positionedBenchmarkCount={filteredBenchmarks.filter((item) => benchmarkCoordinates(item)).length}
      />
      <MapControls
        locating={geolocation.loading}
        onLocate={locate}
        hasTerritory={Boolean(territoryCoordinates)}
        onTerritory={returnToTerritory}
        onBrazil={showBrazil}
        onPanel={onPanel}
      />
      {mapScope === 'local' && <RegionalMetricsPanel context={regionalContext} />}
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
      {role === 'manager' && mapScope === 'local' && regionalContext?.status === 'PENDING_GEOMETRY' && (
        <div className="map-geometry-pending absolute bottom-20 left-1/2 z-20 w-[min(430px,calc(100%-2rem))] -translate-x-1/2 rounded-2xl border border-amber-100 bg-amber-50/95 p-4 text-center shadow-soft backdrop-blur" role="status">
          <p className="text-sm font-bold text-amber-900">Fronteira regional pendente</p>
          <p className="mt-1 text-xs leading-5 text-amber-800">O backend não recebeu uma geometria versionada para este diagnóstico. Nenhuma posição foi simulada.</p>
        </div>
      )}
      <UserMarker map={ready ? mapRef.current : null} coordinates={geolocation.coords} />
    </main>
  )
}
