import { ArrowRight, BookOpen, CheckCircle2, LoaderCircle, Send, Sparkles } from './common/Icons'
import { useEffect, useRef, useState } from 'react'
import { api, readableError } from '../api'
import { formatSector } from '../format'

const suggestions = ['O que a avaliação mostra sobre esta região?', 'Como interpretar os níveis de maturidade?', 'Quais limites desses dados devo considerar?']
const maturityLabels = { SEM_PROGRESSO: 'Sem progresso', INICIAL: 'Inicial', INTERMEDIARIO: 'Intermediário', AVANCADO: 'Avançado', NAO_AVALIADO: 'Não avaliado', NAO_SE_APLICA: 'Não se aplica' }

export default function AssistantView({ user, diagnostic, onPriorities, onAccount }) {
  const [context, setContext] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [answer, setAnswer] = useState(null)
  const [asked, setAsked] = useState('')
  const [generation, setGeneration] = useState(0)
  const mounted = useRef(false)
  const answerRef = useRef(null)
  useEffect(() => {
    let active = true
    mounted.current = true
    setLoading(true); setError('')
    api.assistantContext().then(value => { if (active) setContext(value) })
      .catch(error => { if (active) setError(readableError(error, 'Não foi possível consultar a base da sua região.')) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false; mounted.current = false }
  }, [generation])

  const ask = async (event) => {
    event.preventDefault()
    if (busy || !question.trim() || !context?.available) return
    const submitted = question.trim()
    setBusy(true); setError(''); setAnswer(null); setAsked(submitted)
    try {
      const result = await api.askAssistant(submitted)
      if (mounted.current) setAnswer(result)
    } catch (error) {
      if (mounted.current) setError(readableError(error, 'Não foi possível concluir a análise. Tente novamente.'))
    } finally { if (mounted.current) setBusy(false) }
  }
  useEffect(() => { if (answer) answerRef.current?.focus() }, [answer])
  const source = context?.sources[0]
  return (
    <main className="assistant-page">
      <section className="assistant-heading">
        <span className="eyebrow"><Sparkles size={15} /> Assistente IA</span>
        <h1>Entenda os dados.<br /><span>Prepare sua decisão.</span></h1>
        <p>Faça uma pergunta sobre a governança climática da sua região. A IA consulta a base disponível e explica a resposta com a fonte utilizada.</p>
        <div className="scope-pill"><span className="scope-dot" /> {user.jurisdiction.city}/{user.jurisdiction.state}<span>·</span>{formatSector(user.sector)}<button onClick={onAccount}>Alterar</button></div>
      </section>
      <div className="assistant-grid">
        <section className="assistant-workspace" aria-label="Consulta à inteligência artificial">
          <div className="assistant-workspace__title"><span className="ai-symbol"><Sparkles size={23} /></span><div><h2>Como posso ajudar?</h2><p>Uma pergunta por consulta, com base nos dados da região.</p></div></div>
          {loading && <p role="status" className="assistant-status"><LoaderCircle size={17} className="spin" /> Consultando a base da região…</p>}
          {!loading && context?.scope === 'STATE' && <div className="notice notice--info">A base disponível é de <strong>{source?.region_name}/{source?.state}</strong>. A resposta usará o recorte estadual; não há avaliação municipal correspondente nesta importação.</div>}
          {!loading && context?.scope === 'DISTRICT' && <div className="notice notice--info">A avaliação cobre o <strong>Distrito Federal</strong>. Os dados não distinguem regiões administrativas.</div>}
          {!loading && context && !context.available && <div className="notice notice--warning"><strong>{context.sources.length ? 'A conexão com a IA precisa ser configurada.' : 'Sua região ainda não tem uma avaliação nesta base.'}</strong><p>{context.sources.length ? 'Os dados abaixo continuam disponíveis para consulta.' : 'Confira seu CEP e setor em Minha conta. Você também pode explorar as regiões em Dados públicos.'}</p><button type="button" className="text-button" onClick={onAccount}>Conferir minha região <ArrowRight size={15} /></button></div>}
          <form onSubmit={ask} className="assistant-compose">
            <label htmlFor="regional-question">Sua pergunta</label>
            <textarea id="regional-question" placeholder="Ex.: o que significa a cobertura da avaliação da minha região?" value={question} onChange={event => setQuestion(event.target.value)} minLength={5} maxLength={1500} required disabled={loading || busy || !context?.available} />
            <div><small>Use apenas informações institucionais, sem dados pessoais.</small><button className="button button--primary" disabled={loading || busy || !context?.available || question.trim().length < 5}>{busy ? <><LoaderCircle size={17} className="spin" /> Analisando…</> : <><Send size={17} /> Perguntar à IA</>}</button></div>
          </form>
          <div className="assistant-suggestions" aria-label="Sugestões de perguntas">{suggestions.map(text => <button key={text} type="button" disabled={busy || !context?.available} onClick={() => { setQuestion(text); document.getElementById('regional-question')?.focus() }}>{text}<ArrowRight size={14} /></button>)}</div>
          {error && <div className="notice notice--error" role="alert">{error}{!context && <button className="text-button" onClick={() => setGeneration(value => value + 1)}>Tentar novamente</button>}</div>}
          {busy && <p className="assistant-status" role="status">A IA está lendo a base e preparando a resposta. Isso pode levar alguns segundos.</p>}
          {answer && <article className="assistant-answer" ref={answerRef} tabIndex={-1} aria-label="Resposta da IA"><span className="eyebrow"><Sparkles size={14} /> Leitura assistida</span><h3>{asked}</h3><div className="assistant-answer__text">{answer.answer}</div><div className="assistant-citations">{answer.sources.map(item => <span key={item.id}><BookOpen size={14} /> {item.region_name} · avaliação {item.assessment_version}</span>)}</div><small>Revise a interpretação antes de utilizá-la em uma decisão pública.</small></article>}
        </section>
        <aside className="assistant-sidebar">
          <section className="assistant-source"><span className="eyebrow"><BookOpen size={14} /> Base da consulta</span><h2>{source ? `${source.region_name}/${source.state}` : 'Dados regionais'}</h2>{source ? <><p>{source.region_type} · avaliação {source.assessment_version}</p><div className="source-coverage"><strong>{source.evaluated_count}<small> / {source.item_count}</small></strong><span>itens avaliados</span></div><dl>{Object.entries(source.maturity_counts).map(([name, count]) => <div key={name}><dt>{maturityLabels[name] || name}</dt><dd>{count}</dd></div>)}</dl><p className="source-note">Fonte: base ClimatonBrasil importada. As contagens descrevem maturidade de governança, não ocorrência de desastres.</p></> : <p>{loading ? 'Carregando avaliação…' : 'Nenhuma avaliação disponível para esta consulta.'}</p>}</section>
          <section className="assistant-next"><span className="eyebrow">Da leitura à ação</span><h2>Quer construir um plano?</h2><ol><li><CheckCircle2 size={15} /> Consulte a base com a IA.</li><li>Escolha um desafio em Prioridades.</li><li>Responda 5 perguntas e revise o plano sugerido.</li></ol><button className="button button--secondary" onClick={onPriorities}>Ver prioridades <ArrowRight size={16} /></button><p>{diagnostic?.status === 'READY' ? 'As prioridades da sua região estão disponíveis.' : 'Abra Prioridades para consultar os desafios disponíveis na sua região.'}</p></section>
        </aside>
      </div>
    </main>
  )
}
