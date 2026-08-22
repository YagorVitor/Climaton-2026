import { MAPBOX_CONFIG } from '../config/mapbox'

export function isBrazilCoordinate(coordinates) {
  if (!Array.isArray(coordinates) || coordinates.length < 2) return false
  const [longitude, latitude] = coordinates.map(Number)
  const [[west, south], [east, north]] = MAPBOX_CONFIG.brazilBounds
  return Number.isFinite(longitude)
    && Number.isFinite(latitude)
    && longitude >= west
    && longitude <= east
    && latitude >= south
    && latitude <= north
}

export function formatCoordinates(coordinates) {
  if (!isBrazilCoordinate(coordinates)) return 'Coordenadas indisponíveis'
  return `${coordinates[1].toFixed(4)}, ${coordinates[0].toFixed(4)}`
}
