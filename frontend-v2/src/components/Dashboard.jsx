import { motion } from 'motion/react'
import { ArrowRight, ChevronDown, Database, Filter, LoaderCircle, Map, Sparkles } from './common/Icons'
import { diagnosticMessages, percent, priorityMeta, problemTitle, score } from '../format'

function PriorityBadge({ band }) {
  const meta = priorityMeta[band] || priorityMeta.GREEN
  return <span className={`priority-badge priority-badge--${meta.tone}`}><i />{meta.label}</span>
}

function ProblemCard({ item, prominent = false, onOpen }) {
  const initial = item.criteria.every(criterion => criterion.score === null)
  return (
    <motion.button
      initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(item.rank - 1, 3) * 0.065 }} whileHover={{ y: -3 }} whileTap={{ scale: 0.99 }}
      type="button"
      className={`problem-card problem-card--${(priorityMeta[item.priority_band] || priorityMeta.GREEN).tone} ${prominent ? 'problem-card--prominent' : ''}`}
      onClick={() => onOpen(item)}
      aria-label={`Abrir prioridade ${item.rank}: ${problemTitle(item)}`}
    >
      <span className="rank-number">{String(item.rank).padStart(2, '0')}</span>
      <div className="problem-card__body">
        <div className="problem-card__head">
          <h3>{problemTitle(item)}</h3>
          <PriorityBadge band={item.priority_band} />
          {item.is_recommended && <div className="recommended"><Sparkles size={13} /> Sugestão principal</div>}
        </div>
        <span className="problem-axis">{item.axis_name} · {item.item_identifier}</span>
      </div>
      <div className="problem-card__metrics">
        {initial ? <div><strong>{item.maturity_status === 'SEM_PROGRESSO' ? 'Sem progresso' : 'Inicial'}</strong><small>Maturidade na avaliação</small></div> : <><div><strong>{score(item.priority_score)}</strong><small>Prioridade</small></div><div><strong>{percent(item.coverage)}</strong><small>Cobertura</small></div><div><strong>{percent(item.confidence)}</strong><small>Confiança</small></div></>}
      </div>
      <span className="card-link" aria-hidden="true"><ArrowRight size={17} /></span>
    </motion.button>
  )
}

export default function Dashboard({ diagnostic, regionalContext, items, loading, onOpen, onLoadMore, hasMore, onViewMap, onRetry, onAssistant }) {
  if (loading && !diagnostic) return <div className="page-loader"><LoaderCircle className="spin" /> Carregando diagnóstico persistido…</div>
  if (!diagnostic) return <motion.main initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="dashboard-page"><div className="pending-state"><Database size={28} /><h2>Não foi possível carregar o diagnóstico</h2><p>Você pode tentar novamente ou consultar o mapa público.</p><button className="button button--primary" onClick={onRetry}>Tentar novamente</button></div></motion.main>
  if (diagnostic.status !== 'READY') {
    return (
      <motion.main initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="dashboard-page">
        <section className="page-heading"><span className="eyebrow">Diagnóstico regional e setorial</span><h1>Prioridades climáticas</h1></section>
        <div className="pending-state"><Database size={28} /><h2>As prioridades ainda precisam de validação</h2><p>{diagnosticMessages[diagnostic.status] || 'O diagnóstico ainda está em processamento.'} Por isso, a geração de planos ainda não está disponível para esta região. Você já pode usar a IA para entender a base climática.</p><div className="pending-actions"><button className="button button--primary" onClick={onAssistant}><Sparkles size={17} /> Abrir assistente IA</button><button className="button button--secondary" disabled={loading} onClick={onRetry}>Verificar prioridades novamente</button></div></div>
      </motion.main>
    )
  }
  const top = items.filter((item) => item.is_top_three).slice(0, 3)
  const rest = items.filter((item) => !item.is_top_three)
  const initial = diagnostic.weights_version === 'governance-gap-v1'
  return (
    <motion.main initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="dashboard-page">
      <section className="page-heading page-heading--actions">
        <div><span className="eyebrow">Diagnóstico regional e setorial</span><h1>Prioridades climáticas</h1><p>Escolha um desafio para consultar casos semelhantes ou criar um plano com a IA.</p></div>
        <button type="button" className="button button--secondary" onClick={onViewMap}><Map size={17} /> Explorar no mapa</button>
      </section>

      <section className="summary-grid">
        <article><div><span>Top destacado</span><strong>{regionalContext?.metrics.top_three_count ?? top.length}</strong></div><Sparkles size={17} /></article>
        <article><div><span>Base da seleção</span><strong>{initial ? 'Maturidade observada' : diagnostic.run_version}</strong></div><Database size={17} /></article>
        <article><div><span>Problemas classificados</span><strong>{regionalContext?.metrics.ranked_count ?? diagnostic.items.length}</strong></div><Map size={17} /></article>
      </section>

      {initial && <div className="notice notice--info"><strong>Um ponto de partida para o seu plano</strong><p>A seleção usa as lacunas registradas na avaliação de {top[0]?.jurisdiction.entity_name}. Itens sem progresso aparecem antes dos iniciais; empates seguem a ordem da fonte. A IA vai formular perguntas específicas sobre o problema que você escolher para preparar o plano. Impacto, urgência e recursos ainda precisam ser contextualizados.</p></div>}

      <section className="top-section">
        <div className="section-title"><div><span>Escolha por onde começar</span><h2>{initial ? 'Top 3 · lacunas de governança' : '3 desafios mais críticos'}</h2></div><p>Clique em um desafio para iniciar</p></div>
        <div className="top-grid">{top.map((item) => <ProblemCard key={item.id} item={item} prominent onOpen={onOpen} />)}</div>
      </section>

      <section className="ranking-section">
        <div className="section-title"><div><span>Ranking persistido</span><h2>Todos os problemas analisados</h2></div><span className="filter-chip"><Filter size={14} /> Ordem de prioridade</span></div>
        <div className="ranking-table">
          {rest.map((item) => (
            <button type="button" className="ranking-row" key={item.id} onClick={() => onOpen(item)} aria-label={`Abrir prioridade ${item.rank}: ${problemTitle(item)}`}>
              <span className="ranking-row__rank">{item.rank}</span>
              <span className={`status-dot status-dot--${(priorityMeta[item.priority_band] || priorityMeta.GREEN).tone}`} />
              <span className="ranking-row__content"><strong>{problemTitle(item)}</strong><small>{item.axis_name} · {item.item_identifier}</small></span>
              <span className="ranking-row__metric"><strong>{score(item.priority_score)}</strong><small>pontos</small></span>
              <span className="ranking-row__confidence"><strong>{percent(item.confidence)}</strong><small>confiança</small></span>
              <ArrowRight size={17} />
            </button>
          ))}
          {!rest.length && <div className="empty-row">Use “carregar ranking” para exibir os demais itens já classificados.</div>}
        </div>
        {hasMore && <button type="button" className="load-more" onClick={onLoadMore} disabled={loading}>{loading ? <LoaderCircle className="spin" size={17} /> : <ChevronDown size={17} />} Ver mais prioridades</button>}
      </section>
    </motion.main>
  )
}

export { PriorityBadge }
