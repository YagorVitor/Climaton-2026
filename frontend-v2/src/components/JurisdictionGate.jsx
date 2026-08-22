import { ArrowLeft, Building2, CheckCircle2, LoaderCircle, MapPin, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { api, readableError } from '../api'
import { formatSector } from '../format'
import Brand from './common/Brand'

export default function JurisdictionGate({ user, onConfirmed, onExit }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const confirm = async () => {
    setBusy(true); setError('')
    try { onConfirmed(await api.updateProfile({ jurisdiction_confirmed: true })) }
    catch (requestError) { setError(readableError(requestError)) }
    finally { setBusy(false) }
  }

  return (
    <main className="gate-shell">
      <header className="gate-header"><Brand /><button className="text-button" onClick={onExit}><ArrowLeft size={16} /> Sair</button></header>
      <section className="gate-card">
        <span className="gate-icon"><MapPin size={25} /></span>
        <span className="eyebrow">Confirmação territorial</span>
        <h1>Este é o seu escopo de atuação?</h1>
        <p>O diagnóstico usa a jurisdição derivada do CEP institucional. Confirme antes de acessar as prioridades.</p>
        <div className="jurisdiction-box">
          <div><Building2 size={18} /><span><small>Jurisdição</small><strong>{user.jurisdiction.city} · {user.jurisdiction.state}</strong></span></div>
          <div><ShieldCheck size={18} /><span><small>Setor</small><strong>{formatSector(user.sector)}</strong></span></div>
        </div>
        {error && <div className="notice notice--error">{error}</div>}
        <button className="button button--primary button--large" onClick={confirm} disabled={busy}>{busy ? <LoaderCircle className="spin" size={18} /> : <><CheckCircle2 size={18} /> Confirmar e abrir diagnóstico</>}</button>
        <p className="fine-print">A confirmação fica registrada para auditoria. Alterações posteriores de CEP exigem nova confirmação.</p>
      </section>
    </main>
  )
}
