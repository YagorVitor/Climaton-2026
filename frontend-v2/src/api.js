const API_BASE = String(import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')
const SESSION_KEY = 'ecodados-v2-session'
const IDEMPOTENCY_PREFIX = 'ecodados-v2-idempotency'

let accessToken = null
let refreshInFlight = null
let sessionRevision = 0
const benchmarkRequests = new Map()

function requireSessionRevision(revision) {
  if (revision !== sessionRevision) throw new ApiError({ status: 401, code: 'INVALID_SESSION' })
}

async function fetchWithTimeout(url, options, timeout = 60000) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)
  try {
    return await fetch(url, { ...options, signal: controller.signal })
  } catch (error) {
    throw new ApiError({ status: 0, code: error.name === 'AbortError' ? 'REQUEST_TIMEOUT' : 'NETWORK_ERROR' })
  } finally { clearTimeout(timer) }
}

function requestId() {
  return crypto.randomUUID()
}

function storedSession() {
  try {
    return JSON.parse(sessionStorage.getItem(SESSION_KEY) || 'null')
  } catch {
    return null
  }
}

function safeUser(user) {
  if (!user) return null
  return {
    id: user.id,
    full_name: user.full_name,
    sector: user.sector,
    jurisdiction: user.jurisdiction,
    jurisdiction_confirmed: user.jurisdiction_confirmed,
    role: user.role,
  }
}

function saveSession(refreshToken, user) {
  sessionStorage.setItem(
    SESSION_KEY,
    JSON.stringify({ refreshToken, user: safeUser(user) }),
  )
}

function forgetSession() {
  sessionRevision += 1
  refreshInFlight = null
  accessToken = null
  sessionStorage.removeItem(SESSION_KEY)
}

export function idempotencyKey(operation, resourceId, persistent = true) {
  const storageKey = `${IDEMPOTENCY_PREFIX}:${operation}:${resourceId}`
  if (persistent) {
    const current = sessionStorage.getItem(storageKey)
    if (current) return current
  }
  const value = `${operation}-${crypto.randomUUID()}`
  if (persistent) sessionStorage.setItem(storageKey, value)
  return value
}

export class ApiError extends Error {
  constructor({ status, code, message, requestId: responseRequestId, details }) {
    super(message || 'Não foi possível concluir a solicitação.')
    this.name = 'ApiError'
    this.status = status
    this.code = code || 'HTTP_ERROR'
    this.requestId = responseRequestId
    this.details = details || []
  }
}

async function parse(response) {
  const isJson = (response.headers.get('content-type') || '').includes('application/json')
  const payload = isJson && response.status !== 204 ? await response.json() : null
  if (response.ok) return payload
  const error = payload?.error || {}
  throw new ApiError({
    status: response.status,
    code: error.code,
    message: error.message,
    requestId: error.request_id || response.headers.get('x-request-id'),
    details: error.details,
  })
}

async function refresh() {
  if (refreshInFlight) return refreshInFlight
  const revision = sessionRevision
  const saved = storedSession()
  if (!saved?.refreshToken) {
    throw new ApiError({ status: 401, code: 'INVALID_SESSION', message: 'Sua sessão expirou.' })
  }
  refreshInFlight = fetchWithTimeout(`${API_BASE}/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Request-ID': requestId() },
    body: JSON.stringify({ refresh_token: saved.refreshToken }),
  })
    .then(parse)
    .then((tokens) => {
      requireSessionRevision(revision)
      accessToken = tokens.access_token
      saveSession(tokens.refresh_token, saved.user)
      return saved.user
    })
    .catch((error) => {
      if (revision === sessionRevision && (error.status === 401 || error.status === 403)) forgetSession()
      throw error
    })
    .finally(() => {
      if (revision === sessionRevision) refreshInFlight = null
    })
  return refreshInFlight
}

async function request(path, options = {}) {
  const revision = sessionRevision
  const {
    method = 'GET', body, authenticated = true, idempotency, retry = true,
  } = options
  if (authenticated && !accessToken) await refresh()
  if (authenticated) requireSessionRevision(revision)
  const headers = { 'X-Request-ID': requestId() }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (authenticated && accessToken) headers.Authorization = `Bearer ${accessToken}`
  if (idempotency) headers['Idempotency-Key'] = idempotency
  const response = await fetchWithTimeout(`${API_BASE}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (authenticated) requireSessionRevision(revision)
  if (authenticated && retry && response.status === 401) {
    await refresh()
    return request(path, { ...options, retry: false })
  }
  return parse(response)
}

export function readableError(error, fallback = 'Não foi possível concluir a operação.') {
  if (!(error instanceof ApiError)) return fallback
  const messages = {
    REQUEST_TIMEOUT: 'A resposta demorou mais que o esperado. Tente novamente.',
    NETWORK_ERROR: 'Não foi possível conectar ao serviço. Confira a conexão e tente novamente.',
    BENCHMARK_CONFLICT: 'Este caso já foi enviado ou revisado. Atualize a lista para consultar o estado atual.',
    BENCHMARK_INVALID_STATE: 'Aguarde a conclusão do relatório antes de enviar o benchmark.',
    BENCHMARK_SIMILARITY_UNAVAILABLE: 'A consulta de casos semelhantes está indisponível. Tente novamente em instantes.',
    CEP_NOT_FOUND: 'CEP institucional não encontrado. Confira o número informado.',
    CEP_SERVICE_UNAVAILABLE: 'A consulta de CEP está indisponível. Tente novamente em instantes.',
    INVALID_CREDENTIALS: 'E-mail ou senha inválidos.',
    INVALID_SESSION: 'Sua sessão expirou. Entre novamente.',
    AUTH_RATE_LIMITED: 'Muitas tentativas de acesso. Aguarde antes de tentar novamente.',
    CHAT_CLOSED: 'O chatbot foi encerrado porque este fluxo já terminou.',
  }
  const validation = error.details
    .map((detail) => detail?.message || detail?.msg)
    .filter(Boolean)
    .join(' ')
  const text = messages[error.code] || validation || (error.status >= 500 ? fallback : error.message) || fallback
  return text
}

export const api = {
  storedUser: () => safeUser(storedSession()?.user),
  restore: async () => {
    if (!storedSession()?.refreshToken) return null
    await refresh()
    const user = safeUser(await request('/auth/me'))
    saveSession(storedSession()?.refreshToken, user)
    return user
  },
  login: async (email, password) => {
    const result = await request('/auth/login', {
      method: 'POST', body: { email, password }, authenticated: false,
    })
    forgetSession()
    accessToken = result.tokens.access_token
    const user = safeUser(result.user)
    saveSession(result.tokens.refresh_token, user)
    return user
  },
  register: (payload) => request('/auth/register', {
    method: 'POST', body: payload, authenticated: false,
  }),
  logout: async () => {
    const token = accessToken
    forgetSession()
    if (token) await parse(await fetchWithTimeout(`${API_BASE}/auth/logout`, {
      method: 'POST', headers: { Authorization: `Bearer ${token}`, 'X-Request-ID': requestId() },
    }))
  },
  updateProfile: async (payload) => {
    const user = safeUser(await request('/manager/profile', { method: 'PATCH', body: payload }))
    saveSession(storedSession()?.refreshToken, user)
    return user
  },
  topProblems: () => request('/manager/problems/top'),
  assistantContext: () => request('/manager/assistant/context'),
  askAssistant: (question) => request('/manager/assistant/questions', { method: 'POST', body: { question } }),
  geospatialContext: () => request('/manager/geospatial-context'),
  problems: ({ limit = 20, cursor } = {}) => {
    const query = new URLSearchParams({ limit: String(limit) })
    if (cursor) query.set('cursor', cursor)
    return request(`/manager/problems?${query}`)
  },
  problem: (id) => request(`/manager/problems/${encodeURIComponent(id)}`),
  selectProblem: (runId, problemId, selectionReason = null) => request(
    `/manager/prioritizations/${encodeURIComponent(runId)}/selection`,
    { method: 'POST', body: { problem_id: problemId, selection_reason: selectionReason } },
  ),
  createQuestionnaire: (problemId, key) => request(
    `/manager/problems/${encodeURIComponent(problemId)}/questionnaire`,
    { method: 'POST', idempotency: key },
  ),
  answerQuestionnaire: (id, answers, key) => request(
    `/manager/questionnaires/${encodeURIComponent(id)}/answers`,
    { method: 'POST', body: { answers }, idempotency: key },
  ),
  actionPlan: (id) => request(`/manager/action-plans/${encodeURIComponent(id)}`),
  decidePlan: (id, decision, reviewComment = null) => request(
    `/manager/action-plans/${encodeURIComponent(id)}/decision`,
    { method: 'POST', body: { decision, review_comment: reviewComment } },
  ),
  completeStep: (planId, stepId) => request(
    `/manager/action-plans/${encodeURIComponent(planId)}/steps/${encodeURIComponent(stepId)}`,
    { method: 'PATCH', body: { completed: true } },
  ),
  chat: (planId, message) => request(
    `/manager/action-plans/${encodeURIComponent(planId)}/chat/messages`,
    {
      method: 'POST',
      body: { message },
      idempotency: idempotencyKey('chat', `${planId}:${crypto.randomUUID()}`, false),
    },
  ),
  submitResolution: (planId, payload, key) => request(
    `/manager/action-plans/${encodeURIComponent(planId)}/resolution`,
    { method: 'POST', body: payload, idempotency: key },
  ),
  resolution: (planId) => request(
    `/manager/action-plans/${encodeURIComponent(planId)}/resolution`,
  ),
  submitBenchmark: (resolutionId, payload) => request(
    `/manager/resolutions/${encodeURIComponent(resolutionId)}/benchmark`,
    { method: 'POST', body: payload },
  ),
  similarBenchmarks: (problemId) => {
    const key = `${sessionRevision}:${problemId}`
    if (!benchmarkRequests.has(key)) benchmarkRequests.set(key,
      request(`/manager/problems/${encodeURIComponent(problemId)}/benchmarks?limit=20`)
        .finally(() => benchmarkRequests.delete(key)))
    return benchmarkRequests.get(key)
  },
  reviewBenchmarks: (status, offset = 0) => request(`/review/benchmark-cases?${new URLSearchParams({ status, offset, limit: 20 })}`),
  reviewBenchmarkDetail: id => request(`/review/benchmark-cases/${encodeURIComponent(id)}`),
  reviewBenchmark: (id, payload) => request(`/review/benchmark-cases/${encodeURIComponent(id)}/decision`, { method: 'POST', body: payload }),
  publicBenchmarks: () => request('/public/benchmarks?limit=100', { authenticated: false }),
  publicProblems: () => request('/public/problems?region_limit=100', { authenticated: false }),
}
