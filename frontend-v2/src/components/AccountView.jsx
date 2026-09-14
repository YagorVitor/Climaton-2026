import { CheckCircle2, LoaderCircle, MapPin } from './common/Icons'
import { useState } from 'react'
import { api, readableError } from '../api'
import { formatSector, maskCep } from '../format'

export function RegionForm({ user, onUpdated, onCancel }) {
  const [cep, setCep] = useState(maskCep(user.jurisdiction.cep || ''))
  const [sector, setSector] = useState(user.sector)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async event => {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const body = { sector }
      if (cep.replace(/\D/g, '') !== user.jurisdiction.cep.replace(/\D/g, '')) body.cep = cep
      await onUpdated(await api.updateProfile(body))
    } catch (error) { setError(readableError(error)) }
    finally { setBusy(false) }
  }
  return <form className="region-form" onSubmit={submit}><label className="field"><span>CEP institucional</span><input value={cep} onChange={event => setCep(maskCep(event.target.value))} inputMode="numeric" minLength={9} required /></label><label className="field"><span>Setor de atuação</span><select value={sector} onChange={event => setSector(event.target.value)}><option value="meio_ambiente">Meio ambiente</option><option value="saude">Saúde</option><option value="financas">Finanças</option><option value="defesa_civil">Defesa civil</option><option value="infraestrutura">Infraestrutura</option></select></label>{error && <div className="notice notice--error" role="alert">{error}</div>}<div className="region-form__actions"><button className="button button--primary" disabled={busy}>{busy ? <LoaderCircle size={16} className="spin" /> : 'Salvar região e setor'}</button>{onCancel && <button className="text-button" type="button" onClick={onCancel} disabled={busy}>Cancelar</button>}</div><p>Ao alterar o CEP, você confirma a nova região antes de continuar.</p></form>
}

export default function AccountView({ user, onUpdated, onLogout }) {
  const [saved, setSaved] = useState(false)
  return <main className="account-page"><span className="eyebrow">Minha conta</span><h1>Seu espaço de trabalho</h1><p>Confira a região e o setor usados nas consultas e nos planos.</p><section className="account-card"><h2>{user.full_name}</h2><div className="scope-pill"><MapPin size={16} /> {user.jurisdiction.city}/{user.jurisdiction.state} · {formatSector(user.sector)}</div>{saved && <div className="notice notice--success" role="status"><CheckCircle2 size={16} /> Dados atualizados.</div>}<RegionForm user={user} onUpdated={async value => { await onUpdated(value); setSaved(true) }} /></section><button className="button button--secondary" onClick={onLogout}>Sair da minha conta</button></main>
}
