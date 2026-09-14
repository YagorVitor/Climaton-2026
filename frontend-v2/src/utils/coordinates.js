import { MAPBOX_CONFIG } from '../config/mapbox'

export function isWorldCoordinate(coordinates) {
  return Array.isArray(coordinates) && coordinates.length === 2
    && coordinates.every(Number.isFinite)
    && Math.abs(coordinates[0]) <= 180 && Math.abs(coordinates[1]) <= 90
}

export function isMapBounds(coordinates) {
  if (!Array.isArray(coordinates) || coordinates.length !== 4) return false
  const [west, south, east, north] = coordinates
  return isWorldCoordinate([west, south]) && isWorldCoordinate([east, north])
    && west < east && south < north
}

export function isBrazilCoordinate(coordinates) {
  if (!isWorldCoordinate(coordinates)) return false
  const [longitude, latitude] = coordinates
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
