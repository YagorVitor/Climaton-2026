import { LoaderCircle } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { api, readableError } from './api'
import AuthView from './components/AuthView'
import Dashboard from './components/Dashboard'
import JurisdictionGate from './components/JurisdictionGate'
import ProblemDetail from './components/ProblemDetail'
import PublicExperience from './components/PublicExperience'
import Workflow from './components/Workflow'
import Header from './components/layout/Header'

const MapContainer = lazy(() => import('./components/map/MapContainer'))

function mergeProblems(current, incoming) {
  const items = new Map(current.map((item) => [item.id, item]))
  incoming.forEach((item) => items.set(item.id, item))
  return [...items.values()].sort((a, b) => a.rank - b.rank)
}

export default function App() {
  const [restoring, setRestoring] = useState(true)
  const [user, setUser] = useState(api.storedUser())
  const [accessMode, setAccessMode] = useState(api.storedUser() ? 'manager' : 'citizen')
  const [view, setView] = useState('panel')
  const [diagnostic, setDiagnostic] = useState(null)
  const [regionalContext, setRegionalContext] = useState(null)
  const [problems, setProblems] = useState([])
  const [nextCursor, setNextCursor] = useState(null)
  const [fullStarted, setFullStarted] = useState(false)
  const [loading, setLoading] = useState(false)
  const [selected, setSelected] = useState(null)
  const [workflowProblem, setWorkflowProblem] = useState(null)
  const [publicCases, setPublicCases] = useState([])
  const [publicRegions, setPublicRegions] = useState([])
  const [assessmentRegions, setAssessmentRegions] = useState([])
  const [globalError, setGlobalError] = useState('')

  const loadDiagnostic = useCallback(async () => {
    setLoading(true); setGlobalError('')
    try {
      const response = await api.topProblems()
      setDiagnostic(response); setProblems(response.items); setNextCursor(null); setFullStarted(false)
      try {
        setRegionalContext(await api.geospatialContext())
      } catch (geospatialError) {
        setRegionalContext(null)
        setGlobalError(readableError(geospatialError, 'O contexto geográfico regional não está disponível.'))
      }
    } catch (error) { setGlobalError(readableError(error, 'Não foi possível carregar o diagnóstico.')) }
    finally { setLoading(false) }
  }, [])

  useEffect(() => {
    let active = true
    Promise.allSettled([api.restore(), api.publicBenchmarks(), api.publicProblems()])
      .then(async ([sessionResult, casesResult, regionsResult]) => {
        if (!active) return
        if (casesResult.status === 'fulfilled') setPublicCases(casesResult.value.items)
        if (regionsResult.status === 'fulfilled') {
          setPublicRegions(regionsResult.value.regions)
          setAssessmentRegions(regionsResult.value.assessment_regions || [])
        }
        if (sessionResult.status === 'fulfilled' && sessionResult.value) {
          setUser(sessionResult.value)
          setAccessMode('manager')
          if (sessionResult.value.jurisdiction_confirmed) await loadDiagnostic()
        } else setUser(null)
      })
      .finally(() => { if (active) setRestoring(false) })
    return () => { active = false }
  }, [loadDiagnostic])

  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: 'instant' })
  }, [view])

  const authenticated = async (authenticatedUser) => {
    setUser(authenticatedUser)
    setAccessMode('manager')
    if (authenticatedUser.jurisdiction_confirmed) await loadDiagnostic()
  }

  const logout = async () => {
    try { await api.logout() } catch { /* a sessão local é removida mesmo sem resposta */ }
    setUser(null); setAccessMode('citizen'); setDiagnostic(null); setRegionalContext(null); setProblems([]); setSelected(null); setWorkflowProblem(null)
  }

  const loadMore = async () => {
    if (loading || (fullStarted && !nextCursor)) return
    setLoading(true); setGlobalError('')
    try {
      const response = await api.problems({ limit: 20, cursor: fullStarted ? nextCursor : null })
      setProblems((current) => mergeProblems(current, response.items))
      setNextCursor(response.next_cursor); setFullStarted(true)
    } catch (error) { setGlobalError(readableError(error, 'Não foi possível carregar o ranking.')) }
    finally { setLoading(false) }
  }

  const openProblem = useCallback(async (problem) => {
    setSelected(problem); setGlobalError('')
    try {
      const detail = await api.problem(problem.id)
      setSelected(detail)
      setProblems((current) => mergeProblems(current, [detail]))
    } catch (error) { setGlobalError(readableError(error, 'Não foi possível carregar o detalhe.')) }
  }, [])

  if (restoring) return <div className="boot-screen"><LoaderCircle className="spin" size={24} /><strong>Conectando ao Écodados</strong><span>Restaurando sessão segura e contratos do backend…</span></div>
  if (!user && accessMode === 'citizen') return <PublicExperience publicCases={publicCases} publicRegions={publicRegions} assessmentRegions={assessmentRegions} onExit={() => setAccessMode('manager')} />
  if (!user && accessMode === 'manager') return <AuthView onAuthenticated={authenticated} onBack={() => setAccessMode('citizen')} />
  if (!user.jurisdiction_confirmed) return <JurisdictionGate user={user} onConfirmed={authenticated} onExit={logout} />

  return (
    <div className="app-shell">
      <Header user={user} view={view} onView={setView} onLogout={logout} />
      {globalError && <div className="global-error">{globalError}<button onClick={() => setGlobalError('')}>×</button></div>}
      <div className="app-content">
        {view === 'panel' ? <Dashboard diagnostic={diagnostic} regionalContext={regionalContext} items={problems} loading={loading} onOpen={openProblem} onLoadMore={loadMore} hasMore={!fullStarted || Boolean(nextCursor)} onViewMap={() => setView('map')} /> : <Suspense fallback={<div className="page-loader"><LoaderCircle className="spin" /> Preparando mapa climático…</div>}><MapContainer problems={problems} publicCases={publicCases} publicRegions={publicRegions} assessmentRegions={assessmentRegions} regionalContext={regionalContext} jurisdiction={user.jurisdiction} onOpenProblem={openProblem} onPanel={() => setView('panel')} /></Suspense>}
      </div>
      <ProblemDetail key={selected?.id || 'none'} problem={selected} open={Boolean(selected)} onClose={() => setSelected(null)} onResolve={(problem) => { setSelected(null); setWorkflowProblem(problem) }} />
      <Workflow key={`${diagnostic?.prioritization_run_id || 'none'}:${workflowProblem?.id || 'none'}`} problem={workflowProblem} runId={diagnostic?.prioritization_run_id} open={Boolean(workflowProblem)} onClose={() => setWorkflowProblem(null)} />
    </div>
  )
}
