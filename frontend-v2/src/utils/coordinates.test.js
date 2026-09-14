import { describe, expect, it } from 'vitest'
import { formatCoordinates, isBrazilCoordinate, isMapBounds, isWorldCoordinate } from './coordinates'

describe('coordenadas de mapas', () => {
  it.each([['-47', '-15'], [-47, null], [-47, false], [-47, NaN], [-47, Infinity], [-47, -15, 2], [-15, -47]])('recusa uma posição regional inválida: %j', (...coordinates) => {
    expect(isBrazilCoordinate(coordinates)).toBe(false)
    expect(formatCoordinates(coordinates)).toBe('Coordenadas indisponíveis')
  })
  it('preserva a ordem GeoJSON e formata números inteiros', () => {
    expect(isBrazilCoordinate([-47, -15])).toBe(true)
    expect(formatCoordinates([-47, -15])).toBe('-15.0000, -47.0000')
    expect(formatCoordinates([-47.8883, -15.7961])).toBe('-15.7961, -47.8883')
    expect(formatCoordinates(null)).toBe('Coordenadas indisponíveis')
    expect(isBrazilCoordinate([0, 0])).toBe(false)
  })
  it('distingue GPS válido de uma posição no recorte brasileiro', () => {
    expect(isWorldCoordinate([2.35, 48.86])).toBe(true)
    expect(isBrazilCoordinate([2.35, 48.86])).toBe(false)
    expect(isWorldCoordinate([0, 91])).toBe(false)
  })
  it('recusa limites invertidos, vazios e convertidos de texto', () => {
    expect(isMapBounds([-48, -16, -47, -15])).toBe(true)
    for (const bounds of [[-47, -16, -48, -15], [-48, -15, -47, -16], [-48, -16, -48, -15], ['-48', -16, -47, -15], [-48, null, -47, 2]]) {
      expect(isMapBounds(bounds)).toBe(false)
    }
  })
})
