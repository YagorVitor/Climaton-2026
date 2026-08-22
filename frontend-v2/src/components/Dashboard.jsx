import { ArrowRight, ChevronDown, Database, Filter, LoaderCircle, Map, Sparkles } from 'lucide-react'
import { diagnosticMessages, percent, priorityMeta, problemTitle, score } from '../format'

function PriorityBadge({ band }) {
  const meta = priorityMeta[band] || priorityMeta.GREEN
  return <span className={`priority-badge priority-badge--${meta.tone}`}><i />{meta.label}</span>
}

function ProblemCard({ item, prominent = false, onOpen }) {
  return (
    <button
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
        <div><strong>{score(item.priority_score)}</strong><small>Prioridade</small></div>
        <div><strong>{percent(item.coverage)}</strong><small>Cobertura</small></div>
        <div><strong>{percent(item.confidence)}</strong><small>Confiança</small></div>
      </div>
      <span className="card-link" aria-hidden="true"><ArrowRight size={17} /></span>
    </button>
  )
}

export default function Dashboard({ diagnostic, regionalContext, items, loading, onOpen, onLoadMore, hasMore, onViewMap }) {
  if (loading && !diagnostic) return <div className="page-loader"><LoaderCircle className="spin" /> Carregando diagnóstico persistido…</div>
  if (!diagnostic) return null
  if (diagnostic.status !== 'READY') {
    return (
      <main className="dashboard-page">
        <section className="page-heading"><span className="eyebrow">Diagnóstico regional e setorial</span><h1>Prioridades climáticas</h1></section>
        <div className="pending-state"><Database size={28} /><h2>Diagnóstico ainda não disponível</h2><p>{diagnosticMessages[diagnostic.status] || 'O diagnóstico ainda está em processamento.'}</p><code>{diagnostic.status}</code></div>
      </main>
    )
  }
  const top = items.filter((item) => item.is_top_three).slice(0, 3)
  const rest = items.filter((item) => !item.is_top_three)
  return (
    <main className="dashboard-page">
      <section className="page-heading page-heading--actions">
        <div><span className="eyebrow">Diagnóstico regional e setorial</span><h1>Prioridades climáticas</h1><p>Ranking completo calculado pelo backend. A IA contextualiza; a decisão final é sua.</p></div>
        <button type="button" className="button button--secondary" onClick={onViewMap}><Map size={17} /> Explorar no mapa</button>
      </section>

      <section className="summary-grid">
        <article><div><span>Top destacado</span><strong>{regionalContext?.metrics.top_three_count ?? top.length}</strong></div><Sparkles size={17} /></article>
        <article><div><span>Versão do ranking</span><strong>{diagnostic.run_version}</strong></div><Database size={17} /></article>
        <article><div><span>Problemas classificados</span><strong>{regionalContext?.metrics.ranked_count ?? diagnostic.items.length}</strong></div><Map size={17} /></article>
      </section>

      <section className="top-section">
        <div className="section-title"><div><span>Atenção imediata</span><h2>3 desafios mais críticos</h2></div><p>Execução <strong>{diagnostic.run_version}</strong></p></div>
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
    </main>
  )
}

export { PriorityBadge }
