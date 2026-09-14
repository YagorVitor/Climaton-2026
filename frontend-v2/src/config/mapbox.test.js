import { afterEach, expect, it, vi } from 'vitest'

afterEach(() => { vi.unstubAllEnvs(); vi.resetModules() })

it.each(['', ' ', '999', 'invalid'])('usa a visão brasileira quando a configuração é inválida: %j', async (value) => {
  vi.stubEnv('VITE_MAP_DEFAULT_LONGITUDE', value)
  vi.stubEnv('VITE_MAP_DEFAULT_LATITUDE', value)
  vi.stubEnv('VITE_MAP_DEFAULT_ZOOM', value)
  vi.resetModules()
  const { MAPBOX_CONFIG } = await import('./mapbox')
  expect(MAPBOX_CONFIG.defaultCenter).toEqual([-54.2, -14.2])
  expect(MAPBOX_CONFIG.defaultZoom).toBe(2.7)
})
