import { describe, expect, it } from 'vitest'
import { formatCoordinates, isBrazilCoordinate } from './coordinates'

describe('coordinate rules', () => {
  it('accepts longitude/latitude inside Brazil and rejects inverted or invalid input', () => {
    expect(isBrazilCoordinate([-47.8883, -15.7961])).toBe(true)
    expect(isBrazilCoordinate([-15.7961, -47.8883])).toBe(false)
    expect(isBrazilCoordinate([0, 0])).toBe(false)
    expect(isBrazilCoordinate(['invalid', -15])).toBe(false)
  })

  it('formats territorial coordinates without changing their order', () => {
    expect(formatCoordinates([-47.8883, -15.7961])).toBe('-15.7961, -47.8883')
    expect(formatCoordinates(null)).toBe('Coordenadas indisponíveis')
  })
})
