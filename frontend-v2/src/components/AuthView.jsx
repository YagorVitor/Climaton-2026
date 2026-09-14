import { ArrowLeft, ArrowRight, Eye, EyeOff, Leaf, LoaderCircle, ShieldCheck } from './common/Icons'
import { useState } from 'react'
import { api, readableError } from '../api'
import { maskCep, maskCpf, maskPhone } from '../format'
import { INSECURE_CONTEXT_MESSAGE, isSecureBrowserContext } from '../utils/security'
import Brand from './common/Brand'

const initialRegistration = {
  full_name: '', cpf: '', phone: '', email: '', cep: '', sector: 'meio_ambiente',
  password: '', password_confirmation: '',
}

function Field({ label, children, wide = false, hint }) {
  return (
    <label className={wide ? 'field field--wide' : 'field'}>
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  )
}

export default function AuthView({ onAuthenticated, onBack, mode = 'login', onModeChange }) {
  const setMode = onModeChange
  const [login, setLogin] = useState({ email: '', password: '' })
  const [registration, setRegistration] = useState(initialRegistration)
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const insecureContext = !isSecureBrowserContext()

  const submitLogin = async (event) => {
    event.preventDefault()
    if (insecureContext) {
      setError(INSECURE_CONTEXT_MESSAGE); return
    }
    setBusy(true); setError('')
    try {
      await onAuthenticated(await api.login(login.email.trim(), login.password))
    } catch (requestError) {
      setError(readableError(requestError, 'Não foi possível entrar.'))
    } finally { setBusy(false) }
  }

  const submitRegistration = async (event) => {
    event.preventDefault()
    setError(''); setNotice('')
    if (insecureContext) {
      setError(INSECURE_CONTEXT_MESSAGE); return
    }
    if (registration.password !== registration.password_confirmation) {
      setError('As senhas não coincidem.'); return
    }
    setBusy(true)
    try {
      await api.register({
        full_name: registration.full_name.trim(), cpf: registration.cpf,
        phone: registration.phone, email: registration.email.trim(), cep: registration.cep,
        sector: registration.sector, password: registration.password,
      })
      setLogin({ email: registration.email.trim(), password: registration.password })
      setRegistration(initialRegistration)
      setMode('login')
      try {
        await onAuthenticated(await api.login(registration.email.trim(), registration.password))
      } catch {
        setNotice('Seu cadastro foi criado. Entre com seu e-mail e senha para continuar.')
      }
    } catch (requestError) {
      setError(readableError(requestError, 'Não foi possível criar o cadastro.'))
    } finally { setBusy(false) }
  }

  const updateRegistration = (field, value) => {
    const masks = { cpf: maskCpf, phone: maskPhone, cep: maskCep }
    setRegistration((current) => ({ ...current, [field]: masks[field] ? masks[field](value) : value }))
  }

  return (
    <main className="auth-shell">
      <section className="auth-story">
        <Brand inverse />
        <div className="auth-story__copy">
          <span className="eyebrow eyebrow--light"><Leaf size={14} /> Inteligência climática aplicada</span>
          <h1>Da informação<br />à ação climática.</h1>
          <p>Um espaço para entender a sua região, consultar a IA e construir planos com base em evidências.</p>
          <ol className="auth-journey"><li><span>01</span><div><strong>Entre e confirme sua região</strong><small>Seu CEP institucional define o contexto.</small></div></li><li><span>02</span><div><strong>Converse com o assistente IA</strong><small>Entenda os dados e veja de onde vêm.</small></div></li><li><span>03</span><div><strong>Avance para um plano</strong><small>Escolha uma prioridade validada e revise a sugestão.</small></div></li></ol>
        </div>
        <div className="auth-proof">
          <ShieldCheck size={19} />
          <div><strong>A decisão continua com você</strong><span>Interpretações e sugestões sempre sujeitas à sua revisão.</span></div>
        </div>
      </section>

      <section className="auth-panel">
        <button className="auth-back" type="button" onClick={onBack} disabled={busy}>Consultar dados públicos <ArrowRight size={16} /></button>
        <div className={`auth-card ${mode === 'register' ? 'auth-card--wide' : ''}`}>
          <div className="auth-mobile-brand"><Brand /></div>
          <span className="eyebrow">Área do gestor</span>
          <h2>{mode === 'login' ? 'Entre no seu espaço' : 'Crie seu acesso institucional'}</h2>
          <p className="auth-card__lead">
            {mode === 'login' ? 'Acesse o assistente IA, os dados da sua região e seus planos.' : 'Após o cadastro, você confirma sua região e já pode acessar o assistente.'}
          </p>
          {notice && <div className="notice notice--success">{notice}</div>}
          {error && <div className="notice notice--error" role="alert">{error}</div>}
          {insecureContext && <div className="notice notice--warning" role="alert">Acesso institucional bloqueado nesta URL HTTP. Use HTTPS antes de informar senha, CPF ou telefone.</div>}

          {mode === 'login' ? (
            <form onSubmit={submitLogin} className="auth-form">
              <Field label="E-mail institucional" wide>
                <input type="email" autoComplete="email" value={login.email} onChange={(event) => setLogin({ ...login, email: event.target.value })} placeholder="gestor@orgao.gov.br" required />
              </Field>
              <Field label="Senha" wide>
                <div className="password-field">
                  <input type={showPassword ? 'text' : 'password'} autoComplete="current-password" value={login.password} onChange={(event) => setLogin({ ...login, password: event.target.value })} required />
                  <button type="button" onClick={() => setShowPassword((value) => !value)} aria-label="Alternar visibilidade da senha">{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button>
                </div>
              </Field>
              <button className="button button--primary button--large" disabled={busy || insecureContext} title={insecureContext ? 'Use HTTPS para enviar credenciais.' : undefined}>
                {busy ? <LoaderCircle className="spin" size={18} /> : <>Entrar <ArrowRight size={18} /></>}
              </button>
            </form>
          ) : (
            <form onSubmit={submitRegistration} className="registration-grid">
              <Field label="Nome completo" wide><input value={registration.full_name} onChange={(event) => updateRegistration('full_name', event.target.value)} required /></Field>
              <Field label="CPF"><input inputMode="numeric" value={registration.cpf} onChange={(event) => updateRegistration('cpf', event.target.value)} placeholder="000.000.000-00" required /></Field>
              <Field label="Telefone institucional"><input inputMode="tel" value={registration.phone} onChange={(event) => updateRegistration('phone', event.target.value)} placeholder="(61) 99999-9999" required /></Field>
              <Field label="E-mail institucional" wide><input type="email" value={registration.email} onChange={(event) => updateRegistration('email', event.target.value)} required /></Field>
              <Field label="CEP institucional"><input inputMode="numeric" value={registration.cep} onChange={(event) => updateRegistration('cep', event.target.value)} placeholder="00000-000" required /></Field>
              <Field label="Setor de atuação">
                <select value={registration.sector} onChange={(event) => updateRegistration('sector', event.target.value)}>
                  <option value="saude">Saúde</option><option value="financas">Finanças</option>
                  <option value="meio_ambiente">Meio ambiente</option><option value="defesa_civil">Defesa civil</option>
                  <option value="infraestrutura">Infraestrutura</option>
                </select>
              </Field>
              <Field label="Senha" hint="Mínimo de 12 caracteres">
                <input type="password" autoComplete="new-password" minLength={12} value={registration.password} onChange={(event) => updateRegistration('password', event.target.value)} required />
              </Field>
              <Field label="Confirmar senha"><input type="password" autoComplete="new-password" minLength={12} value={registration.password_confirmation} onChange={(event) => updateRegistration('password_confirmation', event.target.value)} required /></Field>
              <button className="button button--primary button--large field--wide" disabled={busy || insecureContext} title={insecureContext ? 'Use HTTPS para enviar dados institucionais.' : undefined}>{busy ? <LoaderCircle className="spin" size={18} /> : <>Criar cadastro <ArrowRight size={18} /></>}</button>
            </form>
          )}
          <button className="auth-switch" type="button" disabled={busy} onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(''); setNotice('') }}>
            {mode === 'login' ? 'Primeiro acesso? Criar conta' : 'Já tenho conta. Entrar'}
          </button>
        </div>
      </section>
    </main>
  )
}
