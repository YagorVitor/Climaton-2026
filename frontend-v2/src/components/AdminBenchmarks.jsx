import { useCallback, useEffect, useRef, useState } from 'react'
import { motion } from 'motion/react'
import { api, readableError } from '../api'
import { CheckCircle2, XCircle, ShieldCheck, BookOpen, MapPin, Mail, Sparkles, ArrowRight, LoaderCircle, ClipboardCheck, Clock, Globe2, LogOut } from './common/Icons'
import Brand from './common/Brand'

const statuses = [['PENDING_REVIEW', 'Em revisão', Clock], ['APPROVED', 'Aprovados', CheckCircle2], ['REJECTED', 'Não publicados', XCircle]]
const date = value => value ? new Intl.DateTimeFormat('pt-BR', { dateStyle: 'medium' }).format(new Date(value)) : '—'

function Review({ item, onReviewed }) {
  const [summary, setSummary] = useState(item.public_summary)
  const [comment, setComment] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const pending = item.status === 'PENDING_REVIEW'
  const canApprove = item.publication_authorized && item.contact_authorized && item.report_ready
  const decide = async decision => {
    if (busy) return
    setBusy(true); setError('')
    try {
      await api.reviewBenchmark(item.id, { decision, review_comment: comment.trim() || null, ...(decision === 'APPROVE' ? { public_summary: summary.trim() } : {}) })
      onReviewed(decision)
    } catch (failure) { setError(readableError(failure, 'Não foi possível salvar a revisão. Atualize a fila para conferir o estado do caso.')) }
    finally { setBusy(false) }
  }
  return <motion.article className="review-detail" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
    <div className="review-detail__heading"><span className="eyebrow">{item.axis_name} · recebido em {date(item.created_at)}</span><h2>{item.report_title || item.public_summary}</h2><p><MapPin size={18} /> {item.jurisdiction_city}/{item.jurisdiction_state}</p></div>
    <div className="review-detail__columns"><div className="review-evidence">
      <section><h3><BookOpen size={21} /> O problema e a execução</h3><p>{item.problem_context || 'Contexto do relatório indisponível.'}</p><h4>Ações relatadas</h4><ul>{item.actions_reported.map(value => <li key={value}>{value}</li>)}</ul>{item.outcomes_reported.length > 0 && <><h4>Resultados relatados</h4><ul>{item.outcomes_reported.map(value => <li key={value}>{value}</li>)}</ul></>}</section>
      <section><h3><ClipboardCheck size={21} /> Declaração do gestor</h3><strong>{item.statement?.responsible_agency_name || 'Órgão não informado'}</strong><p>{item.statement?.completion_description}</p><span className="eyebrow">Referência oficial</span><p className="review-reference">{item.statement?.official_document_reference || 'Não disponível'}</p><small>A referência foi informada pelo gestor; confira a documentação antes de aprovar.</small></section>
      <section className="review-caveats"><h3>Pendências de verificação</h3>{item.pending_verifications.length ? <ul>{item.pending_verifications.map(value => <li key={value}>{value}</li>)}</ul> : <p>Nenhuma informação de verificação disponível.</p>}</section>
      <details><summary>Rastreabilidade da análise</summary><p>Problema: {item.problem_id}</p><p>Relatório: {item.resolution_id}</p><ul>{item.source_ids.map(value => <li key={value}>{value}</li>)}</ul></details>
    </div><aside className="review-publication">
      <section className="review-preview"><span className="eyebrow"><Globe2 size={16} /> Prévia da publicação</span><h3>{item.jurisdiction_city}/{item.jurisdiction_state}</h3>{pending ? <label>Resumo público<textarea rows={6} minLength={20} maxLength={4000} value={summary} onChange={event => { setSummary(event.target.value); setConfirmed(false) }} /></label> : <p>{item.public_summary}</p>}<small>Este é o texto que aparecerá no catálogo e no mapa.</small><div className="review-location"><MapPin size={19} /><span>{item.position ? 'Marcador no centro da região, com coordenadas da base. Não é o endereço do órgão.' : 'Localização não disponível. O caso poderá ser consultado sem marcador no mapa.'}</span></div></section>
      <section><h3><ShieldCheck size={21} /> Autorizações</h3><p className={item.publication_authorized ? 'consent-ok' : 'inline-error'}>{item.publication_authorized ? '✓' : '×'} Publicação autorizada pelo gestor</p><p className={item.contact_authorized ? 'consent-ok' : 'inline-error'}>{item.contact_authorized ? '✓' : '×'} Contato autorizado entre gestores</p><div className="review-contact"><Mail size={20} /><div><strong>{item.institutional_contact_label}</strong><p>{item.institutional_contact_email}</p><small>Disponível aos gestores quando a IA identificar um caso semelhante.</small></div></div></section>
      {pending ? <section className="review-decision"><h3>Sua revisão</h3><label>Observação da revisão<textarea rows={3} maxLength={1000} value={comment} onChange={event => setComment(event.target.value)} placeholder="Registre ajustes ou o motivo de não publicar." /></label><label className="review-confirm"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />Conferi o resumo, a referência e o contato institucional para publicação.</label>{!canApprove && <p role="alert" className="inline-error">A aprovação depende das duas autorizações e de um relatório concluído.</p>}{error && <p role="alert" className="inline-error">{error}</p>}<button className="button button--primary" disabled={busy || !confirmed || !canApprove || summary.trim().length < 20} onClick={() => decide('APPROVE')}>{busy ? <LoaderCircle className="spin" size={19} /> : <CheckCircle2 size={19} />} Aprovar e publicar</button><button className="button review-reject" disabled={busy || !comment.trim()} onClick={() => decide('REJECT')}><XCircle size={19} /> Não publicar</button><small>Para não publicar, informe o motivo acima.</small></section> : <section className="review-completed"><CheckCircle2 size={24} /><strong>{item.status === 'APPROVED' ? 'Publicação aprovada' : 'Caso não publicado'}</strong><p>Revisado em {date(item.reviewed_at)}</p><p>{item.review_comment || 'Sem observações adicionais.'}</p></section>}
    </aside></div>
  </motion.article>
}

export default function AdminBenchmarks({ user, onLogout, onPublic, onPublished }) {
  const [status, setStatus] = useState('PENDING_REVIEW')
  const [items, setItems] = useState([])
  const [offset, setOffset] = useState(0)
  const [nextOffset, setNextOffset] = useState(null)
  const [selected, setSelected] = useState(null)
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(false)
  const [detailLoading, setDetailLoading] = useState(false)
  const [error, setError] = useState('')
  const [detailError, setDetailError] = useState('')
  const [notice, setNotice] = useState('')
  const [revision, setRevision] = useState(0)
  const generation = useRef(0)
  useEffect(() => {
    let active = true
    setLoading(true); setError(''); setItems([]); setSelected(null); setDetail(null)
    api.reviewBenchmarks(status, offset).then(result => {
      if (!active) return
      setItems(result.items); setNextOffset(result.next_offset); setSelected(result.items[0]?.id || null)
    }).catch(failure => { if (active) setError(readableError(failure)) }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [status, offset, revision])
  const loadDetail = useCallback(async id => {
    const request = ++generation.current
    setDetail(null); setDetailError('')
    if (!id) { setDetailLoading(false); return }
    setDetailLoading(true)
    try { const result = await api.reviewBenchmarkDetail(id); if (request === generation.current) setDetail(result) }
    catch (failure) { if (request === generation.current) setDetailError(readableError(failure)) }
    finally { if (request === generation.current) setDetailLoading(false) }
  }, [])
  useEffect(() => { loadDetail(selected); return () => { generation.current += 1 } }, [selected, loadDetail])
  const reviewed = decision => {
    setNotice(decision === 'APPROVE' ? 'Benchmark publicado. Ele já pode participar das comparações por IA e aparecer no mapa quando houver localização.' : 'Revisão registrada. Este caso não será publicado.')
    setOffset(0); setRevision(value => value + 1); onPublished()
  }
  return <div className="admin-shell"><header className="workspace-header"><Brand /><span className="admin-header-label"><ShieldCheck size={21} /> Administração</span><div className="workspace-user"><button className="text-button" onClick={onPublic}>Dados públicos</button><span className="workspace-user__name">{user.full_name.split(' ')[0]}</span><button className="logout-button" aria-label="Encerrar sessão" onClick={onLogout}><LogOut size={18} /> Sair</button></div></header>
    <main className="admin-page"><motion.div className="admin-heading" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}><div><span className="eyebrow">Curadoria de conhecimento</span><h1>Experiências que ajudam<br />outras regiões.</h1><p>Revise os casos concluídos e decida o que pode entrar no catálogo de benchmarks.</p></div><div className="admin-flow"><span><ClipboardCheck size={26} /> Caso concluído</span><ArrowRight size={17} /><span><ShieldCheck size={26} /> Sua revisão</span><ArrowRight size={17} /><span><Sparkles size={26} /> Conexão por IA</span></div></motion.div>
    {notice && <div className="admin-notice" role="status"><CheckCircle2 size={21} /><p>{notice}</p><button className="text-button" onClick={() => setNotice('')}>Dispensar</button></div>}
    <div className="review-toolbar"><nav aria-label="Situação dos benchmarks">{statuses.map(([value, label, Icon]) => <button key={value} className={status === value ? 'active' : ''} aria-pressed={status === value} onClick={() => { setOffset(0); setStatus(value) }}><Icon size={20} />{label}</button>)}</nav><button className="text-button" disabled={loading} onClick={() => setRevision(value => value + 1)}>Atualizar fila</button></div>
    {error && <p className="inline-error" role="alert">{error}</p>}
    {loading ? <div className="admin-empty" role="status"><LoaderCircle size={30} className="spin" /><h2>Carregando a fila…</h2></div> : !items.length && !error ? <div className="admin-empty"><ShieldCheck size={52} /><h2>{status === 'PENDING_REVIEW' ? 'Tudo em dia por aqui.' : 'Nenhum caso nesta etapa.'}</h2><p>{status === 'PENDING_REVIEW' ? 'Novos casos aparecem quando um gestor conclui o plano, recebe o relatório e autoriza a publicação e o contato institucional.' : 'As decisões de revisão serão organizadas aqui.'}</p></div> : <div className="review-workspace"><aside className="review-queue" aria-label="Casos para revisão"><span className="eyebrow">{items.length} casos nesta página</span>{items.map(item => <button className={`review-queue-item ${selected === item.id ? 'active' : ''}`} key={item.id} onClick={() => setSelected(item.id)} aria-pressed={selected === item.id}><span><MapPin size={17} />{item.jurisdiction_city}/{item.jurisdiction_state}</span><strong>{item.public_summary}</strong><small>{item.axis_name} · {date(item.created_at)}</small><span className="review-open">Revisar caso <ArrowRight size={17} /></span></button>)}<div className="review-pagination"><button className="text-button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>Anterior</button><button className="text-button" disabled={nextOffset === null} onClick={() => setOffset(nextOffset)}>Próxima</button></div></aside><div>{detailLoading && <div className="admin-empty" role="status"><LoaderCircle className="spin" size={26} /><p>Abrindo evidências…</p></div>}{detailError && <div role="alert" className="admin-empty"><p>{detailError}</p><button className="button" onClick={() => loadDetail(selected)}>Tentar novamente</button></div>}{detail && <Review key={detail.id} item={detail} onReviewed={reviewed} />}</div></div>}
    </main></div>
}
