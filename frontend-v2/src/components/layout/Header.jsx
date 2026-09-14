import { motion } from 'motion/react'
import { BarChart3, LogOut, Map, Sparkles, UserRound } from '../common/Icons'
import Brand from '../common/Brand'

const tabs = [['assistente', 'Assistente IA', Sparkles], ['prioridades', 'Prioridades', BarChart3], ['mapa', 'Mapa', Map], ['conta', 'Minha conta', UserRound]]

export default function Header({ user, view, onView, onLogout }) {
  return <header className="workspace-header"><button className="brand-link" onClick={() => onView('assistente')} aria-label="Écodados, início"><Brand /></button><nav className="workspace-nav" aria-label="Área de trabalho">{tabs.map(([id, label, Icon]) => <a key={id} href={`#/${id}`} className={view === id ? 'active' : ''} aria-current={view === id ? 'page' : undefined}>{view === id && <motion.span className="nav-active-pill" layoutId="workspace-tab" transition={{ type: 'spring', stiffness: 420, damping: 36 }} />}<Icon size={17} /><span>{label}</span></a>)}</nav><div className="workspace-user"><button className="text-button" onClick={() => onView('dados')}>Dados públicos</button><span className="workspace-user__name">{user.full_name.split(' ')[0]}</span><button className="logout-button" onClick={onLogout} aria-label="Encerrar sessão" title="Sair da conta"><LogOut size={17} /><span>Sair</span></button></div></header>
}
