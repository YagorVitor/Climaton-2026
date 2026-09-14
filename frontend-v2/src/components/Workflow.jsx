import { AnimatePresence, motion } from 'motion/react'
import { ArrowLeft, ArrowRight, Bot, Check, CheckCircle2, ChevronRight, Circle, ClipboardCheck, FileCheck2, LoaderCircle, MessageCircle, Send, ShieldCheck, Sparkles, XCircle } from './common/Icons'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, idempotencyKey, readableError } from '../api'
import { problemTitle } from '../format'
import Modal from './common/Modal'

const starts = new Map()
const CHAT_PHASES = new Set(['questions', 'generating', 'review', 'execution'])

function beginWorkflow(runId, problemId) {
  const resource = `${runId}:${problemId}`
  if (!starts.has(resource)) {
    const promise = api.selectProblem(runId, problemId)
      .then(() => api.createQuestionnaire(problemId, idempotencyKey('questionnaire', resource)))
      .then(
        (response) => { starts.delete(resource); return response },
        (error) => { starts.delete(resource); throw error },
      )
    starts.set(resource, promise)
  }
  return starts.get(resource)
}

function validateQuestionnaire(questionnaire) {
  return questionnaire.questions?.length === 5
    && questionnaire.questions.every((question) => question.options?.length === 3)
}

function phaseFromPlan(plan) {
  if (plan.state === 'PLAN_REVIEW') return 'review'
  if (plan.state === 'REJECTED') return 'rejected'
  if (['ACCEPTED', 'IN_PROGRESS'].includes(plan.state)) return 'execution'
  if (plan.state === 'AWAITING_EVIDENCE') return 'completion'
  if (plan.state === 'COMPLETED_REPORTED') return 'reporting'
  return 'generating'
}

function ChatPanel({ planId, messages, setMessages, question }) {
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const bottom = useRef(null)
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }) }, [messages, busy])
  const send = async () => {
    const message = draft.trim()
    if (!message || !planId || busy) return
    setBusy(true); setError('')
    try {
      const turn = await api.chat(planId, message)
      setMessages((current) => [...current, turn.user_message, turn.assistant_message])
      setDraft('')
    } catch (requestError) { setError(readableError(requestError)) }
    finally { setBusy(false) }
  }
  return (
    <aside className="workflow-chat">
      <header><span><Bot size={18} /> Assistente deste caso</span><small>{question ? 'Ao seu lado durante as perguntas' : 'Tire dúvidas sobre o plano e as próximas etapas'}</small></header>
      <div className="chat-messages">
        {!messages.length && <div className="chat-welcome"><Sparkles size={17} /><p>Tire dúvidas sobre o problema, as perguntas ou o plano sugerido.</p></div>}
        {messages.map((message) => <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} key={message.id} className={`chat-bubble chat-bubble--${String(message.role).toLowerCase()}`}>{message.content}</motion.div>)}
        {error && <p className="chat-error">{error}</p>}
        {busy && <p role="status">Preparando resposta…</p>}
        <span ref={bottom} />
      </div>
      {question && <button className="chat-question-help" onClick={() => setDraft(`Pode explicar esta pergunta e como escolher uma alternativa? ${question.text}`)} disabled={busy}>Entender a pergunta atual</button>}
      <div className="chat-compose"><input aria-label="Mensagem para o assistente" value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') send() }} placeholder="Digite uma dúvida…" maxLength={2000} /><button aria-label="Enviar mensagem" onClick={send} disabled={!draft.trim() || busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <Send size={16} />}</button></div>
    </aside>
  )
}

function PlanContent({ plan, review = false, busy, onDecision, onComplete }) {
  return (
    <div className="plan-content">
      <div className="plan-disclaimer"><ShieldCheck size={17} /><span>{plan.disclaimer}</span></div>
      <span className="eyebrow">Sugestão estruturada</span><h3>{plan.objective}</h3><p className="plan-rationale">{plan.rationale}</p>
      {!review && <div className="progress-box"><div><strong>Progresso da execução</strong><span>{plan.completed_steps} de {plan.total_steps} etapas</span></div><div className="progress-track"><i style={{ width: `${plan.progress_percent}%` }} /></div><strong>{plan.progress_percent}%</strong></div>}
      <div className="plan-steps">
        {plan.steps.map((step) => (
          <article className={step.completed ? 'plan-step plan-step--done' : 'plan-step'} key={step.id}>
            <div className="plan-step__number">{step.completed ? <Check size={16} /> : step.order}</div>
            <div className="plan-step__body"><h4>{step.title}</h4><p>{step.description}</p><div className="step-meta"><span><strong>Responsável sugerido</strong>{step.suggested_responsible_role}</span><span><strong>Prazo relativo</strong>{step.relative_deadline}</span></div><details><summary>Indicadores, riscos e recursos</summary><p><strong>Execução:</strong> {step.execution_indicator}</p><p><strong>Resultado:</strong> {step.outcome_indicator}</p>{step.risks.length > 0 && <p><strong>Riscos:</strong> {step.risks.join('; ')}</p>}{step.resources.length > 0 && <p><strong>Recursos:</strong> {step.resources.join('; ')}</p>}</details></div>
            {!review && !step.completed && <button className="complete-step" disabled={busy} onClick={() => onComplete(step.id)}><Circle size={15} /> Marcar concluída</button>}
          </article>
        ))}
      </div>
      {review && <div className="plan-actions"><button className="button button--danger" disabled={busy} onClick={() => onDecision('REJECT')}><XCircle size={17} /> Recusar sugestão</button><button className="button button--primary" disabled={busy} onClick={() => onDecision('ACCEPT')}><CheckCircle2 size={17} /> Aceitar e acompanhar</button></div>}
    </div>
  )
}

export default function Workflow({ problem, runId, open, onClose }) {
  const [attempt, setAttempt] = useState(0)
  const [phase, setPhase] = useState('starting')
  const [questionnaire, setQuestionnaire] = useState(null)
  const [questionIndex, setQuestionIndex] = useState(0)
  const [answers, setAnswers] = useState({})
  const [plan, setPlan] = useState(null)
  const [resolution, setResolution] = useState(null)
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [completion, setCompletion] = useState({ responsible_agency_name: '', completion_description: '', official_document_reference: '' })
  const [benchmark, setBenchmark] = useState({ publication_authorized: false, contact_authorized: false, institutional_contact_label: '', institutional_contact_email: '' })
  const [benchmarkStatus, setBenchmarkStatus] = useState('')

  const hydratePlan = useCallback(async (persistedPlan) => {
    setPlan(persistedPlan)
    const next = phaseFromPlan(persistedPlan)
    if (next !== 'reporting') { setPhase(next); return }
    const persistedResolution = await api.resolution(persistedPlan.id)
    setResolution(persistedResolution)
    setPhase(persistedResolution.report_status === 'READY' ? 'report' : 'reporting')
  }, [])

  useEffect(() => {
    if (!open || !problem || !runId) return undefined
    let active = true
    setPhase('starting'); setError(''); setQuestionIndex(0)
    beginWorkflow(runId, problem.id)
      .then(async (response) => {
        if (!active) return
        if (!validateQuestionnaire(response)) throw new Error('O questionário retornado não respeita o contrato 5 × 3.')
        setQuestionnaire(response)
        setAnswers(Object.fromEntries((response.answers || []).map((answer) => [answer.question_id, answer.option_id])))
        if (response.status !== 'ANSWERED') { setPhase('questions'); return }
        if (!response.action_plan_id) throw new Error('O questionário respondido não possui plano vinculado.')
        await hydratePlan(await api.actionPlan(response.action_plan_id))
      })
      .catch((requestError) => { if (active) { setError(readableError(requestError, requestError.message)); setPhase('failed') } })
    return () => { active = false }
  }, [attempt, hydratePlan, open, problem, runId])

  useEffect(() => {
    if (!open || phase !== 'generating' || !questionnaire?.action_plan_id) return undefined
    let active = true; let timer
    const poll = async () => {
      try {
        const response = await api.actionPlan(questionnaire.action_plan_id)
        if (!active) return
        if (response.job_status === 'FAILED') { setError('A geração falhou com segurança. Nenhum plano inválido foi exibido.'); setPhase('failed'); return }
        if (phaseFromPlan(response) === 'generating') timer = setTimeout(poll, 1800)
        else await hydratePlan(response)
      } catch (requestError) { if (active) { setError(readableError(requestError)); setPhase('failed') } }
    }
    poll()
    return () => { active = false; clearTimeout(timer) }
  }, [hydratePlan, open, phase, questionnaire?.action_plan_id])

  useEffect(() => {
    if (!open || phase !== 'reporting' || !plan?.id) return undefined
    let active = true; let timer
    const poll = async () => {
      try {
        const response = await api.resolution(plan.id)
        if (!active) return
        setResolution(response)
        if (response.report_status === 'READY') setPhase('report')
        else if (response.report_status === 'FAILED') { setError('O relatório não pôde ser gerado.'); setPhase('failed') }
        else timer = setTimeout(poll, 1800)
      } catch (requestError) { if (active) { setError(readableError(requestError)); setPhase('failed') } }
    }
    poll()
    return () => { active = false; clearTimeout(timer) }
  }, [open, phase, plan?.id])

  const questions = questionnaire?.questions || []
  const question = questions[questionIndex]
  const answeredCount = Object.keys(answers).length
  const planId = questionnaire?.action_plan_id || plan?.id

  const continueQuestionnaire = async () => {
    if (questionIndex < 4) { setQuestionIndex((current) => current + 1); return }
    setBusy(true); setError('')
    try {
      const response = await api.answerQuestionnaire(
        questionnaire.id,
        questions.map((item) => ({ question_id: item.id, option_id: answers[item.id] })),
        idempotencyKey('answers', `${runId}:${problem.id}`),
      )
      setQuestionnaire(response); setPhase('generating')
    } catch (requestError) { setError(readableError(requestError)) }
    finally { setBusy(false) }
  }

  const decide = async (decision) => {
    setBusy(true); setError('')
    try { await hydratePlan(await api.decidePlan(plan.id, decision)) }
    catch (requestError) { setError(readableError(requestError)) }
    finally { setBusy(false) }
  }

  const completeStep = async (stepId) => {
    setBusy(true); setError('')
    try { await hydratePlan(await api.completeStep(plan.id, stepId)) }
    catch (requestError) { setError(readableError(requestError)) }
    finally { setBusy(false) }
  }

  const submitResolution = async (event) => {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const response = await api.submitResolution(plan.id, completion, idempotencyKey('resolution', plan.id))
      setResolution(response); setPhase(response.report_status === 'READY' ? 'report' : 'reporting')
    } catch (requestError) { setError(readableError(requestError)) }
    finally { setBusy(false) }
  }

  const submitBenchmark = async (event) => {
    event.preventDefault(); setBusy(true); setError('')
    try { setBenchmarkStatus((await api.submitBenchmark(resolution.id, { ...benchmark, institutional_contact_label: benchmark.institutional_contact_label.trim(), institutional_contact_email: benchmark.institutional_contact_email.trim() })).status) }
    catch (requestError) { setError(readableError(requestError)) }
    finally { setBusy(false) }
  }

  const content = useMemo(() => {
    if (phase === 'starting') return <div className="workflow-loading"><LoaderCircle className="spin" size={25} /><h3>A IA está preparando suas perguntas</h3><p>Ela analisa o problema escolhido e identifica o que precisa saber para elaborar um plano adequado.</p></div>
    if (phase === 'failed') return <div className="workflow-loading workflow-loading--error"><XCircle size={25} /><h3>Não foi possível avançar</h3><p>{error}</p><button className="button button--secondary" onClick={() => setAttempt((current) => current + 1)}>Tentar novamente</button></div>
    if (phase === 'questions' && question) return (
      <div className="question-view">
        <div className="question-progress"><span>Pergunta {questionIndex + 1} de 5</span><strong>{answeredCount * 20}%</strong><div><motion.i initial={false} animate={{ width: `${answeredCount * 20}%` }} /></div></div>
        <span className="question-icon"><MessageCircle size={18} /></span><h3>{question.text}</h3>
        <div className="options">{question.options.map((option) => { const selected = answers[question.id] === option.id; return <motion.button whileHover={{ x: 3 }} whileTap={{ scale: 0.99 }} className={selected ? 'option option--selected' : 'option'} key={option.id} onClick={() => setAnswers((current) => ({ ...current, [question.id]: option.id }))}><span>{selected && <Check size={15} />}</span>{option.label}</motion.button> })}</div>
        <div className="question-actions"><button className="text-button" disabled={questionIndex === 0 || busy} onClick={() => setQuestionIndex((current) => current - 1)}><ArrowLeft size={16} /> Voltar</button><button className="button button--primary" disabled={!answers[question.id] || busy} onClick={continueQuestionnaire}>{busy ? <LoaderCircle className="spin" size={17} /> : <>{questionIndex === 4 ? 'Gerar plano' : 'Continuar'} <ArrowRight size={17} /></>}</button></div>
      </div>
    )
    if (phase === 'generating') return <div className="workflow-loading"><LoaderCircle className="spin" size={25} /><h3>A IA está estruturando a sugestão</h3><p>O processamento ocorre no backend. Você pode fechar esta janela e retomar depois.</p><div className="generating-pulse"><i /><i /><i /></div></div>
    if (phase === 'review' && plan) return <PlanContent plan={plan} review busy={busy} onDecision={decide} />
    if (phase === 'execution' && plan) return <PlanContent plan={plan} busy={busy} onComplete={completeStep} />
    if (phase === 'rejected') return <div className="workflow-loading"><ClipboardCheck size={25} /><h3>Sugestão recusada</h3><p>A decisão humana foi registrada. Nenhuma etapa será executada automaticamente.</p></div>
    if (phase === 'completion') return (
      <form className="completion-form" onSubmit={submitResolution}><span className="eyebrow">Declaração final</span><h3>Registre o que foi executado</h3><p>Esta declaração não comprova automaticamente resultado ou impacto.</p><label><span>Órgão responsável</span><input minLength={2} maxLength={300} value={completion.responsible_agency_name} onChange={(event) => setCompletion({ ...completion, responsible_agency_name: event.target.value })} required /></label><label><span>Descrição da ação executada</span><textarea minLength={10} maxLength={8000} rows={5} value={completion.completion_description} onChange={(event) => setCompletion({ ...completion, completion_description: event.target.value })} required /></label><label><span>Identificador oficial ou URL HTTPS de comprovação</span><input minLength={2} maxLength={1000} value={completion.official_document_reference} onChange={(event) => setCompletion({ ...completion, official_document_reference: event.target.value })} required /></label><button className="button button--primary button--large" disabled={busy}>{busy ? <LoaderCircle className="spin" size={18} /> : <><FileCheck2 size={18} /> Confirmar conclusão reportada</>}</button></form>
    )
    if (phase === 'reporting') return <div className="workflow-loading"><LoaderCircle className="spin" size={25} /><h3>Consolidando relatório privado</h3><p>O chatbot foi encerrado. O relatório está sendo gerado com o histórico autorizado.</p></div>
    if (phase === 'report' && resolution?.report) return (
      <div className="report-view"><div className="report-success"><CheckCircle2 size={23} /><div><span>Relatório consolidado</span><strong>{resolution.report.title}</strong></div></div><p className="report-disclaimer">{resolution.report_disclaimer}</p><section><h4>Resumo executivo</h4><p>{resolution.report.executive_summary}</p></section><section><h4>Contexto do problema</h4><p>{resolution.report.problem_context}</p></section><div className="report-columns"><section><h4>Ações reportadas</h4><ul>{resolution.report.actions_reported.map((item) => <li key={item}>{item}</li>)}</ul></section><section><h4>Verificações pendentes</h4><ul>{resolution.report.pending_verifications.map((item) => <li key={item}>{item}</li>)}</ul></section></div><form className="benchmark-form" onSubmit={submitBenchmark}><h4>Transformar em caso de benchmark</h4><p>Somente após revisão. O contato deve ser institucional e explicitamente autorizado.</p><label className="check-field"><input type="checkbox" checked={benchmark.publication_authorized} onChange={(event) => setBenchmark({ ...benchmark, publication_authorized: event.target.checked })} /> Autorizo a submissão do resumo para revisão</label><label className="check-field"><input type="checkbox" checked={benchmark.contact_authorized} onChange={(event) => setBenchmark({ ...benchmark, contact_authorized: event.target.checked })} /> Autorizo o contato institucional</label><div className="benchmark-inputs"><label><span>Órgão/contato institucional</span><input minLength={2} maxLength={300} value={benchmark.institutional_contact_label} onChange={(event) => setBenchmark({ ...benchmark, institutional_contact_label: event.target.value })} required /></label><label><span>E-mail institucional</span><input type="email" value={benchmark.institutional_contact_email} onChange={(event) => setBenchmark({ ...benchmark, institutional_contact_email: event.target.value })} required /></label></div>{benchmarkStatus ? <div className="notice notice--success">Caso enviado para revisão. A publicação depende de aprovação administrativa.</div> : <button className="button button--secondary" disabled={busy || !benchmark.publication_authorized || !benchmark.contact_authorized}>Enviar para revisão</button>}</form></div>
    )
    return null
  }, [answeredCount, answers, benchmark, benchmarkStatus, busy, completion, error, phase, plan, question, questionIndex, resolution])

  if (!problem) return null
  return (
    <Modal open={open} onClose={onClose} title="Rota de resolução assistida" wide>
      <div className={`workflow-shell ${CHAT_PHASES.has(phase) && planId ? 'workflow-shell--chat' : ''}`}>
        <section className="workflow-main"><div className="workflow-context"><span>{problem.jurisdiction.city}/{problem.jurisdiction.state} · {problem.axis_name}</span><strong>{problemTitle(problem)}</strong></div>{error && phase !== 'failed' && <div className="notice notice--error">{error}</div>}<AnimatePresence mode="wait" initial={false}><motion.div key={phase === 'questions' ? `question-${questionIndex}` : phase} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.2 }}>{content}</motion.div></AnimatePresence></section>
        {CHAT_PHASES.has(phase) && planId && <ChatPanel planId={planId} messages={messages} setMessages={setMessages} question={phase === 'questions' ? question : null} />}
      </div>
    </Modal>
  )
}
