import { BookOpen, Bot, ExternalLink, LoaderCircle, Mail, MapPin, ShieldCheck, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { api, readableError } from '../api'
import { percent, problemTitle, score } from '../format'
import Modal from './common/Modal'
import { PriorityBadge } from './Dashboard'

export default function ProblemDetail({ problem, open, onClose, onResolve }) {
  const [benchmarks, setBenchmarks] = useState(null)
  const [loadingBenchmarks, setLoadingBenchmarks] = useState(false)
  const [error, setError] = useState('')

  const loadBenchmarks = async () => {
    setLoadingBenchmarks(true); setError('')
    try { setBenchmarks((await api.similarBenchmarks(problem.id)).items) }
    catch (requestError) { setError(readableError(requestError)) }
    finally { setLoadingBenchmarks(false) }
  }

  if (!problem) return null
  return (
    <Modal open={open} onClose={onClose} title="Detalhe da prioridade" wide>
      <div className="detail-layout">
        <section className="detail-main">
          <div className="detail-kicker"><PriorityBadge band={problem.priority_band} /><span>#{problem.rank} no ranking</span></div>
          <h2>{problemTitle(problem)}</h2>
          <p className="detail-location"><MapPin size={15} /> {problem.jurisdiction.city}/{problem.jurisdiction.state} · {problem.axis_name}</p>
          <div className="metric-strip"><div><strong>{score(problem.priority_score)}</strong><span>Pontuação final</span></div><div><strong>{percent(problem.coverage)}</strong><span>Cobertura</span></div><div><strong>{percent(problem.confidence)}</strong><span>Confiança</span></div></div>
          <h3>Por que está nesta posição</h3>
          <div className="criteria-list">
            {problem.criteria.map((criterion) => (
              <article key={criterion.criterion}><span>{criterion.criterion}</span><strong>{criterion.score ?? '—'}/5</strong><p>{criterion.explanation || 'Critério sem evidência suficiente.'}</p><small>Autor: {criterion.author || 'não atribuído'} · confiança {percent(criterion.confidence)}</small></article>
            ))}
          </div>
          <div className="source-box"><BookOpen size={17} /><div><strong>Fonte rastreável</strong><span>Base climática · avaliação {problem.source.assessment_version} · registro {problem.source.source_record_number}</span></div></div>
        </section>
        <aside className="detail-aside">
          <div className="consultative-card"><Sparkles size={20} /><strong>Próximo passo consultivo</strong><p>A IA formulará exatamente 5 perguntas com 3 alternativas para contextualizar uma sugestão de plano.</p><button className="button button--accent button--large" onClick={() => onResolve(problem)}><Bot size={18} /> Solicitar sugestão de resolução</button><small><ShieldCheck size={13} /> Sua escolha prevalece e será auditada.</small></div>
          <div className="benchmark-card"><strong>Casos semelhantes</strong><p>A similaridade é classificada pela IA somente entre casos revisados.</p>{benchmarks === null && <button className="text-button" onClick={loadBenchmarks} disabled={loadingBenchmarks}>{loadingBenchmarks ? <LoaderCircle className="spin" size={15} /> : <ExternalLink size={15} />} Consultar benchmark</button>}{error && <p className="inline-error">{error}</p>}{benchmarks?.length === 0 && <p className="empty-copy">Nenhum caso autorizado foi encontrado.</p>}{benchmarks?.map((item) => <article className="benchmark-item" key={item.id}><span className="purple-dot" /><div><strong>{item.public_summary}</strong><small>{item.jurisdiction_city}/{item.jurisdiction_state} · confiança {percent(item.similarity_confidence)}</small><a href={`mailto:${item.institutional_contact_email}`}><Mail size={13} /> {item.institutional_contact_label}</a></div></article>)}</div>
        </aside>
      </div>
    </Modal>
  )
}
