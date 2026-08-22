const API_BASE = String(import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')
const SESSION_KEY = 'ecodados-v2-session'
const IDEMPOTENCY_PREFIX = 'ecodados-v2-idempotency'

let accessToken = null
let refreshInFlight = null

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
  const saved = storedSession()
  if (!saved?.refreshToken) {
    throw new ApiError({ status: 401, code: 'INVALID_SESSION', message: 'Sua sessão expirou.' })
  }
  refreshInFlight = fetch(`${API_BASE}/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Request-ID': requestId() },
    body: JSON.stringify({ refresh_token: saved.refreshToken }),
  })
    .then(parse)
    .then((tokens) => {
      accessToken = tokens.access_token
      saveSession(tokens.refresh_token, saved.user)
      return saved.user
    })
    .catch((error) => {
      forgetSession()
      throw error
    })
    .finally(() => {
      refreshInFlight = null
    })
  return refreshInFlight
}

async function request(path, options = {}) {
  const {
    method = 'GET', body, authenticated = true, idempotency, retry = true,
  } = options
  if (authenticated && !accessToken) await refresh()
  const headers = { 'X-Request-ID': requestId() }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (authenticated && accessToken) headers.Authorization = `Bearer ${accessToken}`
  if (idempotency) headers['Idempotency-Key'] = idempotency
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (authenticated && retry && response.status === 401) {
    await refresh()
    return request(path, { ...options, retry: false })
  }
  return parse(response)
}

export function readableError(error, fallback = 'Não foi possível concluir a operação.') {
  if (!(error instanceof ApiError)) return fallback
  const messages = {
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
  const text = validation || messages[error.code] || error.message || fallback
  return `${text}${error.requestId ? ` · request_id ${error.requestId}` : ''}`
}

export const api = {
  storedUser: () => safeUser(storedSession()?.user),
  restore: async () => {
    if (!storedSession()?.refreshToken) return null
    return refresh()
  },
  login: async (email, password) => {
    const result = await request('/auth/login', {
      method: 'POST', body: { email, password }, authenticated: false,
    })
    accessToken = result.tokens.access_token
    const user = safeUser(result.user)
    saveSession(result.tokens.refresh_token, user)
    return user
  },
  register: (payload) => request('/auth/register', {
    method: 'POST', body: payload, authenticated: false,
  }),
  logout: async () => {
    try {
      if (storedSession()?.refreshToken) await request('/auth/logout', { method: 'POST' })
    } finally {
      forgetSession()
    }
  },
  updateProfile: async (payload) => {
    const user = safeUser(await request('/manager/profile', { method: 'PATCH', body: payload }))
    saveSession(storedSession()?.refreshToken, user)
    return user
  },
  topProblems: () => request('/manager/problems/top'),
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
  similarBenchmarks: (problemId) => request(
    `/manager/problems/${encodeURIComponent(problemId)}/benchmarks?limit=20`,
  ),
  publicBenchmarks: () => request('/public/benchmarks?limit=100', { authenticated: false }),
  publicProblems: () => request('/public/problems?region_limit=100', { authenticated: false }),
}
