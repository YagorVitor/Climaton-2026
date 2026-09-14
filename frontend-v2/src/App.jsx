import { LoaderCircle } from './components/common/Icons'
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, readableError } from './api'
import AdminBenchmarks from './components/AdminBenchmarks'
import AccountView from './components/AccountView'
import AssistantView from './components/AssistantView'
import AuthView from './components/AuthView'
import Dashboard from './components/Dashboard'
import JurisdictionGate from './components/JurisdictionGate'
import ProblemDetail from './components/ProblemDetail'
import PublicExperience from './components/PublicExperience'
import Workflow from './components/Workflow'
import Header from './components/layout/Header'

const MapContainer = lazy(() => import('./components/map/MapContainer'))
const routes = new Set(['entrar', 'cadastro', 'dados', 'assistente', 'prioridades', 'mapa', 'conta', 'revisao'])
const readRoute = () => {
  const value = window.location.hash.replace(/^#\/?/, '')
  return routes.has(value) ? value : api.storedUser() ? 'assistente' : 'entrar'
}
function mergeProblems(current, incoming) {
  const items = new Map(current.map(item => [item.id, item]))
  incoming.forEach(item => items.set(item.id, item))
  return [...items.values()].sort((a, b) => a.rank - b.rank)
}

export default function App() {
  const [route, setRoute] = useState(readRoute)
  const [restoring, setRestoring] = useState(true)
  const [user, setUser] = useState(null)
  const [diagnostic, setDiagnostic] = useState(null)
  const [regionalContext, setRegionalContext] = useState(null)
  const [problems, setProblems] = useState([])
  const [nextCursor, setNextCursor] = useState(null)
  const [fullStarted, setFullStarted] = useState(false)
  const [loading, setLoading] = useState(false)
  const [selected, setSelected] = useState(null)
  const [focusedBenchmark, setFocusedBenchmark] = useState(null)
  const [workflowProblem, setWorkflowProblem] = useState(null)
  const [publicCases, setPublicCases] = useState([])
  const [publicRegions, setPublicRegions] = useState([])
  const [assessmentRegions, setAssessmentRegions] = useState([])
  const [globalError, setGlobalError] = useState('')
  const [publicError, setPublicError] = useState('')
  const [publicLoading, setPublicLoading] = useState(false)
  const detailRequest = useRef(0)
  const privateRequest = useRef(0)
  const navigate = useCallback(value => { window.location.hash = `/${value}`; setRoute(value) }, [])
  useEffect(() => {
    const changed = () => setRoute(readRoute())
    window.addEventListener('hashchange', changed)
    return () => window.removeEventListener('hashchange', changed)
  }, [])
  useEffect(() => { window.scrollTo({ top: 0, left: 0, behavior: 'instant' }) }, [route])
  const loadPublic = useCallback(async () => {
    setPublicLoading(true); setPublicError('')
    const [cases, regions] = await Promise.allSettled([api.publicBenchmarks(), api.publicProblems()])
    if (cases.status === 'fulfilled') setPublicCases(cases.value.items)
    if (regions.status === 'fulfilled') { setPublicRegions(regions.value.regions); setAssessmentRegions(regions.value.assessment_regions || []) }
    if (cases.status === 'rejected' || regions.status === 'rejected') setPublicError('Não foi possível atualizar todos os dados públicos. Tente novamente para consultar a base completa.')
    setPublicLoading(false)
  }, [])
  useEffect(() => { loadPublic() }, [loadPublic])
  const clearPrivate = useCallback(() => {
    privateRequest.current += 1; detailRequest.current += 1
    setDiagnostic(null); setRegionalContext(null); setProblems([]); setNextCursor(null); setFullStarted(false)
    setSelected(null); setFocusedBenchmark(null); setWorkflowProblem(null); setGlobalError(''); setLoading(false)
  }, [])
  const loadDiagnostic = useCallback(async () => {
    const request = ++privateRequest.current
    setLoading(true); setGlobalError('')
    const [result] = await Promise.allSettled([api.topProblems()])
    if (request !== privateRequest.current) return
    const [geometry] = await Promise.allSettled([api.geospatialContext()])
    if (request !== privateRequest.current) return
    if (result.status === 'fulfilled') { setDiagnostic(result.value); setProblems(result.value.items); setNextCursor(null); setFullStarted(false) }
    else setGlobalError(readableError(result.reason, 'Não foi possível carregar as prioridades.'))
    setRegionalContext(geometry.status === 'fulfilled' ? geometry.value : null); setLoading(false)
  }, [])
  useEffect(() => {
    let active = true
    api.restore().then(value => { if (active) setUser(value) })
      .catch(() => { if (active) setUser(null) })
      .finally(() => { if (active) setRestoring(false) })
    return () => { active = false }
  }, [])
  useEffect(() => {
    if (user?.jurisdiction_confirmed && user.role === 'MANAGER') loadDiagnostic()
    return () => { privateRequest.current += 1 }
  }, [user, loadDiagnostic])
  useEffect(() => {
    if (!restoring && user && (route === 'entrar' || route === 'cadastro' || (route === 'revisao' && user.role !== 'ADMIN'))) navigate(user.role === 'ADMIN' ? 'revisao' : 'assistente')
  }, [restoring, user, route, navigate])
  const authenticated = value => { clearPrivate(); setUser(value); navigate(value.role === 'ADMIN' ? 'revisao' : 'assistente') }
  const updated = value => { clearPrivate(); setUser(value) }
  const logout = async () => {
    clearPrivate()
    const request = api.logout()
    setUser(null); navigate('entrar')
    try { await request } catch { /* The private local session was already cleared. */ }
  }
  const loadMore = async () => {
    if (loading || (fullStarted && !nextCursor)) return
    const request = privateRequest.current
    setLoading(true); setGlobalError('')
    try {
      const response = await api.problems({ limit: 20, cursor: fullStarted ? nextCursor : null })
      if (request !== privateRequest.current) return
      setProblems(current => mergeProblems(current, response.items)); setNextCursor(response.next_cursor); setFullStarted(true)
    } catch (error) { if (request === privateRequest.current) setGlobalError(readableError(error)) }
    finally { if (request === privateRequest.current) setLoading(false) }
  }
  const openProblem = useCallback(async problem => {
    const request = ++detailRequest.current
    setSelected(problem); setGlobalError('')
    try {
      const detail = await api.problem(problem.id)
      if (request !== detailRequest.current) return
      setSelected(detail); setProblems(current => mergeProblems(current, [detail]))
    } catch (error) { if (request === detailRequest.current) setGlobalError(readableError(error)) }
  }, [])

  if (restoring) return <div className="boot-screen"><LoaderCircle className="spin" size={24} /><strong>Abrindo o Écodados</strong><span>Verificando seu acesso…</span></div>
  if (route === 'dados') return <PublicExperience publicCases={publicCases} publicRegions={publicRegions} assessmentRegions={assessmentRegions} loading={publicLoading} error={publicError} onRetry={loadPublic} authenticated={Boolean(user)} onExit={() => navigate(user ? user.role === 'ADMIN' ? 'revisao' : 'assistente' : 'entrar')} />
  if (!user) return <AuthView mode={route === 'cadastro' ? 'register' : 'login'} onModeChange={value => navigate(value === 'register' ? 'cadastro' : 'entrar')} onAuthenticated={authenticated} onBack={() => navigate('dados')} />
  if (user.role === 'ADMIN') return <AdminBenchmarks user={user} onLogout={logout} onPublic={() => navigate('dados')} onPublished={loadPublic} />
  if (!user.jurisdiction_confirmed) return <JurisdictionGate user={user} onUpdated={updated} onConfirmed={authenticated} onExit={logout} />
  const scopeKey = `${user.id}:${user.jurisdiction.city}:${user.jurisdiction.state}:${user.sector}`
  return <div className="app-shell workspace-shell">
    <Header user={user} view={route} onView={navigate} onLogout={logout} />
    {globalError && <div className="global-error" role="alert"><span>{globalError}</span><button aria-label="Fechar aviso" onClick={() => setGlobalError('')}>×</button></div>}
    <div className="app-content">
      <div hidden={!['assistente', 'entrar', 'cadastro'].includes(route)}><AssistantView key={scopeKey} user={user} diagnostic={diagnostic} onPriorities={() => navigate('prioridades')} onAccount={() => navigate('conta')} /></div>
      {route === 'conta' && <AccountView key={scopeKey} user={user} onUpdated={updated} onLogout={logout} />}
      {route === 'prioridades' && <Dashboard onRetry={loadDiagnostic} diagnostic={diagnostic} regionalContext={regionalContext} items={problems} loading={loading} onOpen={openProblem} onLoadMore={loadMore} hasMore={!fullStarted || Boolean(nextCursor)} onAssistant={() => navigate('assistente')} onViewMap={() => navigate('mapa')} />}
      {route === 'mapa' && <Suspense fallback={<div className="page-loader"><LoaderCircle className="spin" /> Preparando mapa…</div>}><MapContainer focusedBenchmark={focusedBenchmark} onDismissBenchmark={() => setFocusedBenchmark(null)} problems={problems} publicCases={publicCases} publicRegions={publicRegions} assessmentRegions={assessmentRegions} regionalContext={regionalContext} jurisdiction={user.jurisdiction} onOpenProblem={openProblem} onPanel={() => navigate('prioridades')} /></Suspense>}
    </div>
    <ProblemDetail onShowBenchmark={item => { detailRequest.current += 1; setSelected(null); setFocusedBenchmark(item); navigate('mapa') }} key={selected?.id || 'none'} problem={selected} open={Boolean(selected)} onClose={() => { detailRequest.current += 1; setSelected(null) }} onResolve={problem => { detailRequest.current += 1; setSelected(null); setWorkflowProblem(problem) }} />
    <Workflow key={`${diagnostic?.prioritization_run_id || 'none'}:${workflowProblem?.id || 'none'}`} problem={workflowProblem} runId={diagnostic?.prioritization_run_id} open={Boolean(workflowProblem)} onClose={() => setWorkflowProblem(null)} />
  </div>
}

