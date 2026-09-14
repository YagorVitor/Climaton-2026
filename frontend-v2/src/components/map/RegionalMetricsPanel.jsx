import { Database, ShieldCheck } from '../common/Icons'

export default function RegionalMetricsPanel({ context }) {
  if (!context?.metrics) return null
  const { metrics } = context
  return (
    <aside
      className="regional-metrics-panel"
      aria-labelledby="regional-metrics-title"
      aria-live="polite"
    >
      <header>
        <div>
          <span>Contexto autenticado</span>
          <strong id="regional-metrics-title">{context.scope.region_name}/{context.scope.state_code}</strong>
        </div>
        <ShieldCheck size={17} aria-hidden="true" />
      </header>
      <dl>
        <div><dt>Alta</dt><dd>{metrics.high_priority_count}</dd></div>
        <div><dt>Média</dt><dd>{metrics.medium_priority_count}</dd></div>
        <div><dt>Menor</dt><dd>{metrics.lower_priority_count}</dd></div>
        <div><dt>Classificados</dt><dd>{metrics.ranked_count}</dd></div>
      </dl>
      <footer>
        <Database size={13} aria-hidden="true" />
        <span>Ranking {context.run_version || 'pendente'} · {context.scope.mapping_version || 'sem malha'}</span>
      </footer>
    </aside>
  )
}
