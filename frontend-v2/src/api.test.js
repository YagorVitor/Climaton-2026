import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
let storage
beforeEach(() => {
  vi.resetModules()
  storage = new Map()
  vi.stubGlobal('sessionStorage', {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value),
    removeItem: (key) => storage.delete(key),
  })
})
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

describe('API recovery and benchmark contracts', () => {
  it('restores the current server profile instead of cached jurisdiction or role', async () => {
    storage.set('ecodados-v2-session', JSON.stringify({ refreshToken: 'old', user: { id: 'manager', jurisdiction_confirmed: false } }))
    const fetch = vi.fn()
      .mockResolvedValueOnce(json({ access_token: 'current-access', refresh_token: 'current-refresh' }))
      .mockResolvedValueOnce(json({ id: 'manager', jurisdiction_confirmed: true, jurisdiction: { city: 'São Paulo', state: 'SP' }, role: 'MANAGER' }))
    vi.stubGlobal('fetch', fetch)
    const { api } = await import('./api')
    const user = await api.restore()
    expect(user.jurisdiction.city).toBe('São Paulo')
    expect(user.jurisdiction_confirmed).toBe(true)
    expect(fetch.mock.calls[1][0]).toBe('/api/v1/auth/me')
    expect(fetch.mock.calls[1][1].headers.Authorization).toBe('Bearer current-access')
  })

  it('clears logout immediately and does not erase a subsequent login when the old response arrives', async () => {
    let finishLogout
    const fetch = vi.fn().mockImplementation((url) => {
      if (url.endsWith('/logout')) return new Promise(resolve => { finishLogout = resolve })
      return Promise.resolve(json({ tokens: { access_token: 'access', refresh_token: 'refresh' }, user: { id: 'manager' } }))
    })
    vi.stubGlobal('fetch', fetch)
    const { api } = await import('./api')
    await api.login('test@example.com', 'synthetic-password')
    const logout = api.logout()
    expect(api.storedUser()).toBeNull()
    await api.login('test@example.com', 'synthetic-password')
    finishLogout(new Response(null, { status: 204 }))
    await logout
    expect(api.storedUser().id).toBe('manager')
  })

  it('loads public benchmarks without restoring or exposing a private session', async () => {
    const fetch = vi.fn().mockResolvedValue(json({ items: [] }))
    vi.stubGlobal('fetch', fetch)
    const { api } = await import('./api')
    await api.publicBenchmarks()
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(fetch.mock.calls[0][0]).toBe('/api/v1/public/benchmarks?limit=100')
    expect(fetch.mock.calls[0][1].headers.Authorization).toBeUndefined()
  })

  it('does not restore a logged-out session when a pending refresh completes', async () => {
    storage.set('ecodados-v2-session', JSON.stringify({ refreshToken: 'old', user: { id: 'old-manager' } }))
    let finishRefresh
    const fetch = vi.fn().mockImplementation(() => new Promise(resolve => { finishRefresh = resolve }))
    vi.stubGlobal('fetch', fetch)
    const { api } = await import('./api')
    const pending = expect(api.topProblems()).rejects.toMatchObject({ code: 'INVALID_SESSION' })
    await api.logout()
    finishRefresh(json({ access_token: 'stale', refresh_token: 'stale-refresh' }))
    await pending
    expect(api.storedUser()).toBeNull()
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('does not retry an old account request using a new account session', async () => {
    let finishOldRequest
    const fetch = vi.fn().mockImplementation(url => {
      if (url.endsWith('/problems/top')) return new Promise(resolve => { finishOldRequest = resolve })
      if (url.endsWith('/logout')) return Promise.resolve(new Response(null, { status: 204 }))
      return Promise.resolve(json({ tokens: { access_token: 'access', refresh_token: 'refresh' }, user: { id: 'manager' } }))
    })
    vi.stubGlobal('fetch', fetch)
    const { api } = await import('./api')
    await api.login('first@example.com', 'synthetic-password')
    const pending = expect(api.topProblems()).rejects.toMatchObject({ code: 'INVALID_SESSION' })
    await api.logout()
    await api.login('second@example.com', 'synthetic-password')
    finishOldRequest(json({ error: { code: 'INVALID_SESSION' } }, 401))
    await pending
    expect(api.storedUser().id).toBe('manager')
    expect(fetch.mock.calls.filter(([url]) => url.endsWith('/refresh'))).toHaveLength(0)
  })

  it('shares refresh across concurrent manager requests', async () => {
    storage.set('ecodados-v2-session', JSON.stringify({ refreshToken: 'test-refresh', user: { id: 'manager' } }))
    const fetch = vi.fn().mockImplementation((url) => Promise.resolve(json(url.endsWith('/refresh') ? { access_token: 'test-access', refresh_token: 'rotated' } : { items: [] })))
    vi.stubGlobal('fetch', fetch)
    const { api } = await import('./api')
    await Promise.all([api.topProblems(), api.similarBenchmarks('problem/one')])
    expect(fetch.mock.calls.filter(([url]) => url.endsWith('/refresh'))).toHaveLength(1)
    expect(fetch.mock.calls.find(([url]) => url.includes('/benchmarks'))[0]).toContain('problem%2Fone')
  })

  it('preserves refresh credentials during a temporary network failure', async () => {
    storage.set('ecodados-v2-session', JSON.stringify({ refreshToken: 'test-refresh', user: {} }))
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('network')))
    const { api } = await import('./api')
    await expect(api.restore()).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
    expect(storage.has('ecodados-v2-session')).toBe(true)
  })

  it('discards an invalid refresh credential', async () => {
    storage.set('ecodados-v2-session', JSON.stringify({ refreshToken: 'invalid', user: {} }))
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json({ error: { code: 'INVALID_SESSION' } }, 401)))
    const { api } = await import('./api')
    await expect(api.restore()).rejects.toMatchObject({ status: 401 })
    expect(storage.has('ecodados-v2-session')).toBe(false)
  })

  it('ends a stalled request with a recoverable timeout', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn().mockImplementation((_url, { signal }) => new Promise((_resolve, reject) => signal.addEventListener('abort', () => reject(new DOMException('timeout', 'AbortError'))))))
    const { api } = await import('./api')
    const assertion = expect(api.publicBenchmarks()).rejects.toMatchObject({ code: 'REQUEST_TIMEOUT' })
    await vi.advanceTimersByTimeAsync(60000)
    await assertion
  })

  it('explains benchmark unavailability instead of presenting an empty result', async () => {
    const { ApiError, readableError } = await import('./api')
    expect(readableError(new ApiError({ status: 503, code: 'BENCHMARK_SIMILARITY_UNAVAILABLE' }))).toContain('casos semelhantes está indisponível')
  })
})
