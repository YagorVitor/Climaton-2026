import { ArrowLeft, Building2, CheckCircle2, LoaderCircle, MapPin, ShieldCheck } from './common/Icons'
import { useState } from 'react'
import { api, readableError } from '../api'
import { formatSector } from '../format'
import Brand from './common/Brand'
import { RegionForm } from './AccountView'

export default function JurisdictionGate({ user, onConfirmed, onUpdated, onExit }) {
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const confirm = async () => {
    setBusy(true); setError('')
    try { await onConfirmed(await api.updateProfile({ jurisdiction_confirmed: true })) }
    catch (requestError) { setError(readableError(requestError)) }
    finally { setBusy(false) }
  }

  return (
    <main className="gate-shell">
      <header className="gate-header"><Brand /><button className="text-button" onClick={onExit}><ArrowLeft size={16} /> Sair</button></header>
      <section className="gate-card">
        <span className="gate-icon"><MapPin size={25} /></span>
        <span className="eyebrow">Só falta confirmar sua região</span>
        <h1>Vamos trabalhar com estes dados?</h1>
        <p>Encontramos esta região pelo seu CEP institucional. Confira para que o assistente use o contexto correto.</p>
        <div className="jurisdiction-box">
          <div><Building2 size={18} /><span><small>Jurisdição</small><strong>{user.jurisdiction.city} · {user.jurisdiction.state}</strong></span></div>
          <div><ShieldCheck size={18} /><span><small>Setor</small><strong>{formatSector(user.sector)}</strong></span></div>
        </div>
        {error && <div className="notice notice--error">{error}</div>}
        {editing ? <RegionForm key={user.jurisdiction.cep} user={user} onUpdated={async value => { await onUpdated(value); setEditing(false) }} onCancel={() => setEditing(false)} /> : <><button className="button button--primary button--large" onClick={confirm} disabled={busy}>{busy ? <LoaderCircle className="spin" size={18} /> : <><CheckCircle2 size={18} /> Confirmar e abrir assistente</>}</button><button className="text-button gate-correct" disabled={busy} onClick={() => setEditing(true)}>Corrigir CEP ou setor</button></>}
        <p className="fine-print">A confirmação fica registrada para auditoria. Alterações posteriores de CEP exigem nova confirmação.</p>
      </section>
    </main>
  )
}
