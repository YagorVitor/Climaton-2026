import { BarChart3, LogOut, Map, ShieldCheck } from 'lucide-react'
import Brand from '../common/Brand'

export default function Header({ user, view, onView, onLogout }) {
  return (
    <header className="app-header relative z-40 flex h-[68px] shrink-0 items-center justify-between border-b border-black/5 bg-sand/90 px-4 backdrop-blur-xl sm:px-6 lg:px-8">
      <div className="app-header__brand flex items-center gap-4"><Brand /><span className="divider hidden h-5 w-px bg-black/10 sm:block" /><span className="workspace-label hidden items-center gap-1.5 text-xs font-semibold text-slate-500 sm:flex"><ShieldCheck size={14} /> Gestão pública</span></div>
      <nav className="view-switch absolute left-1/2 flex -translate-x-1/2 rounded-xl bg-black/[0.055] p-1" aria-label="Modo de visualização">
        <button type="button" className={view === 'map' ? 'active' : ''} onClick={() => onView('map')} aria-pressed={view === 'map'}><Map size={16} /> <span className="hidden sm:inline">Mapa</span></button>
        <button type="button" className={view === 'panel' ? 'active' : ''} onClick={() => onView('panel')} aria-pressed={view === 'panel'}><BarChart3 size={16} /> <span className="hidden sm:inline">Painel</span></button>
      </nav>
      <div className="profile-summary">
        <span><strong>{user.full_name.split(' ')[0]}</strong><small>{user.jurisdiction.city}/{user.jurisdiction.state}</small></span>
        <button type="button" onClick={onLogout} aria-label="Encerrar sessão"><LogOut size={18} /></button>
      </div>
    </header>
  )
}
