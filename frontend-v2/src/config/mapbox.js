function numberFromEnv(value, fallback, minimum, maximum) {
  if (value == null || String(value).trim() === '') return fallback
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed >= minimum && parsed <= maximum ? parsed : fallback
}

export const MAPBOX_CONFIG = Object.freeze({
  accessToken: String(import.meta.env.VITE_MAPBOX_ACCESS_TOKEN || import.meta.env.VITE_MAPBOX_TOKEN || '').trim(),
  style: String(import.meta.env.VITE_MAPBOX_STYLE || 'mapbox://styles/mapbox/streets-v12').trim(),
  defaultCenter: [
    numberFromEnv(import.meta.env.VITE_MAP_DEFAULT_LONGITUDE, -54.2, -79.8, -28.5),
    numberFromEnv(import.meta.env.VITE_MAP_DEFAULT_LATITUDE, -14.2, -35.8, 8.5),
  ],
  defaultZoom: numberFromEnv(import.meta.env.VITE_MAP_DEFAULT_ZOOM, 2.7, 1.4, 18),
  brazilBounds: [[-79.8, -35.8], [-28.5, 8.5]],
  maxZoom: 18,
  minZoom: 1.4,
})

function styleParts() {
  const match = /^mapbox:\/\/styles\/([^/]+)\/([^/?#]+)/.exec(MAPBOX_CONFIG.style)
  return { username: match?.[1] || 'mapbox', styleId: match?.[2] || 'streets-v12' }
}

export function mapboxRasterStyle() {
  const { username, styleId } = styleParts()
  return {
    version: 8,
    sources: {
      'mapbox-streets-raster': {
        type: 'raster',
        tiles: [`https://api.mapbox.com/styles/v1/${encodeURIComponent(username)}/${encodeURIComponent(styleId)}/tiles/512/{z}/{x}/{y}@2x?access_token=${encodeURIComponent(MAPBOX_CONFIG.accessToken)}`],
        tileSize: 512,
        attribution: '© Mapbox © OpenStreetMap',
      },
    },
    layers: [{
      id: 'mapbox-streets-raster',
      type: 'raster',
      source: 'mapbox-streets-raster',
      minzoom: 0,
      maxzoom: 22,
    }],
  }
}

export function staticMapUrl(center = MAPBOX_CONFIG.defaultCenter, zoom = MAPBOX_CONFIG.defaultZoom) {
  if (!MAPBOX_CONFIG.accessToken) return ''
  const { username, styleId } = styleParts()
  const [longitude, latitude] = center
  return `https://api.mapbox.com/styles/v1/${encodeURIComponent(username)}/${encodeURIComponent(styleId)}/static/${longitude},${latitude},${zoom},0/1280x720@2x?access_token=${encodeURIComponent(MAPBOX_CONFIG.accessToken)}`
}
