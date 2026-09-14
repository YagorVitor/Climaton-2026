import { BookOpen, Bot, ExternalLink, LoaderCircle, Mail, MapPin, ShieldCheck, Sparkles } from './common/Icons'
import { useEffect, useState } from 'react'
import { api, readableError } from '../api'
import { percent, score } from '../format'
import Modal from './common/Modal'
import { PriorityBadge } from './Dashboard'

export default function ProblemDetail({ problem, open, onClose, onResolve, onShowBenchmark }) {
  const [benchmarks, setBenchmarks] = useState(null)
  const [loadingBenchmarks, setLoadingBenchmarks] = useState(false)
  const [error, setError] = useState('')

  const [retry, setRetry] = useState(0)
  const problemId = problem?.id
  useEffect(() => {
    if (!open || !problemId) return
    let active = true
    setLoadingBenchmarks(true); setError(''); setBenchmarks(null)
    api.similarBenchmarks(problemId).then(result => { if (active) setBenchmarks(result.items) })
      .catch(failure => { if (active) setError(readableError(failure)) })
      .finally(() => { if (active) setLoadingBenchmarks(false) })
    return () => { active = false }
  }, [problemId, open, retry])

  if (!problem) return null
  const initial = problem.criteria.every(criterion => criterion.score === null)
  return (
    <Modal open={open} onClose={onClose} title="Detalhe da prioridade" wide>
      <div className="detail-layout">
        <section className="detail-main">
          <div className="detail-kicker"><PriorityBadge band={problem.priority_band} /><span>#{problem.rank} no ranking</span></div>
          <h2>{problem.axis_name}</h2>
          <p className="detail-location"><MapPin size={15} /> {problem.jurisdiction.city}/{problem.jurisdiction.state} · {problem.axis_name}</p>
          <section className="detail-evidence"><span className="eyebrow">O que a avaliação identificou · {problem.component_identifier}.{problem.item_identifier}</span><p>{problem.description}</p></section>
          {initial ? <div className="notice notice--info"><strong>{problem.maturity_status === 'SEM_PROGRESSO' ? 'Sem progresso' : 'Estágio inicial'} na avaliação de {problem.jurisdiction.entity_name}</strong><p>Esta posição organiza lacunas de maturidade da fonte. Os critérios de impacto, urgência, governabilidade e viabilidade ainda não foram estimados.</p></div> : <div className="metric-strip"><div><strong>{score(problem.priority_score)}</strong><span>Pontuação final</span></div><div><strong>{percent(problem.coverage)}</strong><span>Cobertura</span></div><div><strong>{percent(problem.confidence)}</strong><span>Confiança</span></div></div>}
          <h3>Por que está nesta posição</h3>
          <div className="criteria-list">
            {initial ? <p>Itens sem progresso vêm primeiro, seguidos pelos iniciais. Em caso de empate, mantemos a ordem do registro na fonte. Você pode escolher qualquer desafio.</p> : problem.criteria.map((criterion) => (
              <article key={criterion.criterion}><span>{criterion.criterion}</span><strong>{criterion.score ?? '—'}/5</strong><p>{criterion.explanation || 'Critério sem evidência suficiente.'}</p><small>Autor: {criterion.author || 'não atribuído'} · confiança {percent(criterion.confidence)}</small></article>
            ))}
          </div>
          <div className="source-box"><BookOpen size={17} /><div><strong>Fonte rastreável</strong><span>Base climática · avaliação {problem.source.assessment_version} · registro {problem.source.source_record_number}</span></div></div>
        </section>
        <aside className="detail-aside">
          <div className="consultative-card"><Sparkles size={20} /><strong>Próximo passo consultivo</strong><p>A IA formulará exatamente 5 perguntas com 3 alternativas para contextualizar uma sugestão de plano.</p><button className="button button--accent button--large" onClick={() => onResolve(problem)}><Bot size={18} /> Solicitar sugestão de resolução</button><small><ShieldCheck size={13} /> Sua escolha prevalece e será auditada.</small></div>
          <div className="benchmark-card"><div className="benchmark-intro"><Sparkles size={24} /><strong>Experiências relacionadas</strong></div><p>Casos relacionados ao problema desta prioridade.</p>
            {loadingBenchmarks && <div className="benchmark-loading" role="status"><LoaderCircle className="spin" size={18} /> Analisando casos semelhantes…</div>}
            {error && <><p className="inline-error" role="alert">{error}</p><button className="text-button" onClick={() => setRetry(value => value + 1)}>Tentar novamente</button></>}
            {benchmarks?.length === 0 && <p className="empty-copy">Nenhum caso semelhante autorizado foi encontrado. Você pode continuar com as perguntas e o plano.</p>}
            {benchmarks?.map(item => <article className="benchmark-item" key={item.id}><span className="purple-dot" /><div><strong>{item.case_title || item.public_summary}</strong><p>{item.case_summary || item.similarity_explanation}</p><p>{item.case_summary ? item.similarity_explanation : null}</p><small>{item.jurisdiction_city}/{item.jurisdiction_state}</small><a href={`mailto:${item.institutional_contact_email}`}><Mail size={16} /> {item.institutional_contact_label}</a><button className="benchmark-map-button" onClick={() => onShowBenchmark?.(item)}><MapPin size={18} />{item.position ? 'Ver caso e contato no mapa' : 'Ver contato e região'}</button></div></article>)}
          </div>
        </aside>
      </div>
    </Modal>
  )
}

