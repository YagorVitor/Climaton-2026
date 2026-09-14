import { Mail, MapPin, X } from '../common/Icons'
import { benchmarkEmailLinks, benchmarkIntroduction, isDemoBenchmark } from '../../utils/benchmarkContact'

export default function BenchmarkContact({ item, onClose }) {
  const links = benchmarkEmailLinks(item)
  const demo = isDemoBenchmark(item)
  return <aside id="benchmark-contact" tabIndex={-1} className="map-benchmark-contact" aria-label="Caso semelhante e contato institucional">
    <button className="map-contact-close" aria-label="Fechar contato" onClick={onClose}><X size={18} /></button>
    <span className="eyebrow"><MapPin size={17} />{item.jurisdiction_city}/{item.jurisdiction_state}{demo ? ' · Demonstração' : ''}</span>
    <h2>{item.case_title || item.public_summary}</h2>
    <p className="benchmark-invitation">{benchmarkIntroduction(item)}</p>
    <section className="benchmark-experience"><h3>Relação com sua prioridade{item.target_problem_rank ? ` #${item.target_problem_rank}` : ''}</h3><p>{item.similarity_explanation}</p></section>
    <section className="benchmark-contact-actions"><h3>Contato</h3><strong>{item.institutional_contact_label}</strong><span className="benchmark-email-address">{item.institutional_contact_email}</span><a className="button button--primary" href={links.email}><Mail size={19} /> Escrever e-mail</a><a className="button benchmark-gmail" href={links.gmail} target="_blank" rel="noopener noreferrer">Abrir no Gmail <span aria-hidden="true">↗</span></a><small>Revise a mensagem antes de enviar.</small></section>
    {demo && <p className="benchmark-demo-note">Exemplo fictício para testar o fluxo. O contato é ilustrativo e não pertence à prefeitura.</p>}
    <small>{item.position ? 'O marcador indica a região da experiência, não o endereço do órgão.' : 'A localização do caso ainda não está disponível.'}</small>
  </aside>
}
