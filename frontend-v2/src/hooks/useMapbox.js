import mapboxgl from 'mapbox-gl'
import { useCallback, useEffect, useRef, useState } from 'react'
import { MAPBOX_CONFIG, mapboxRasterStyle } from '../config/mapbox'

export function useMapbox(containerRef) {
  const mapRef = useRef(null)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const [generation, setGeneration] = useState(0)

  useEffect(() => {
    const container = containerRef.current
    if (!container || mapRef.current) return undefined
    if (!MAPBOX_CONFIG.accessToken) {
      setError('Configure VITE_MAPBOX_ACCESS_TOKEN para carregar o mapa.')
      return undefined
    }
    mapboxgl.accessToken = MAPBOX_CONFIG.accessToken
    mapboxgl.setTelemetryEnabled?.(false)

    let disposed = false
    let instance
    let resizeObserver
    let resizeFrame
    let resizeTimer
    const handleLoad = () => {
      if (disposed) return
      instance.setFog({
        color: 'rgb(225, 235, 232)',
        'high-color': 'rgb(176, 205, 199)',
        'horizon-blend': 0.12,
        'space-color': 'rgb(7, 28, 26)',
        'star-intensity': 0.14,
      })
      instance.resize()
      setReady(true)
      setError('')
    }
    const handleError = (event) => {
      if (disposed) return
      const message = String(event?.error?.message || '')
      if (/token|401|403/i.test(message)) {
        setError('O token público do mapa foi recusado. Revise as URLs permitidas no Mapbox.')
      }
    }
    const handleContextLost = (event) => {
      event.preventDefault()
      if (!disposed) {
        setReady(false)
        setError('O navegador perdeu o contexto gráfico. Recarregue o mapa para tentar novamente.')
      }
    }

    try {
      instance = new mapboxgl.Map({
        container,
        style: mapboxRasterStyle(),
        center: MAPBOX_CONFIG.defaultCenter,
        zoom: MAPBOX_CONFIG.defaultZoom,
        pitch: 12,
        projection: 'globe',
        minZoom: MAPBOX_CONFIG.minZoom,
        maxZoom: MAPBOX_CONFIG.maxZoom,
        attributionControl: false,
        antialias: true,
        preserveDrawingBuffer: false,
        fadeDuration: 0,
        renderWorldCopies: false,
      })
      instance.addControl(new mapboxgl.NavigationControl({ showCompass: false }), 'bottom-right')
      instance.addControl(new mapboxgl.AttributionControl({ compact: true }), 'bottom-right')
      instance.on('load', handleLoad)
      instance.on('error', handleError)
      instance.getCanvas().addEventListener('webglcontextlost', handleContextLost)
      mapRef.current = instance
      resizeObserver = new ResizeObserver(() => {
        if (!disposed) instance.resize()
      })
      resizeObserver.observe(container)
      resizeFrame = requestAnimationFrame(() => instance.resize())
      resizeTimer = window.setTimeout(() => instance.resize(), 250)
    } catch {
      setError('O mapa não pôde ser inicializado neste navegador.')
    }

    return () => {
      disposed = true
      setReady(false)
      resizeObserver?.disconnect()
      cancelAnimationFrame(resizeFrame)
      clearTimeout(resizeTimer)
      if (instance) {
        instance.off('load', handleLoad)
        instance.off('error', handleError)
        instance.getCanvas().removeEventListener('webglcontextlost', handleContextLost)
        instance.remove()
      }
      if (mapRef.current === instance) mapRef.current = null
    }
  }, [containerRef, generation])

  const flyTo = useCallback((coordinates, zoom = 11) => {
    mapRef.current?.flyTo({
      center: coordinates,
      zoom,
      pitch: zoom > 4 ? 38 : 12,
      bearing: 0,
      essential: true,
      duration: 1400,
    })
  }, [])

  const fitBounds = useCallback((coordinates) => {
    if (!Array.isArray(coordinates) || coordinates.length !== 4) return
    const [west, south, east, north] = coordinates.map(Number)
    if (![west, south, east, north].every(Number.isFinite)) return
    mapRef.current?.fitBounds([[west, south], [east, north]], {
      padding: 72,
      pitch: 36,
      bearing: 0,
      duration: 1500,
      essential: true,
      maxZoom: 10.5,
    })
  }, [])

  const reload = useCallback(() => {
    setReady(false)
    setError('')
    setGeneration((current) => current + 1)
  }, [])

  return { mapRef, ready, error, setError, flyTo, fitBounds, reload }
}
