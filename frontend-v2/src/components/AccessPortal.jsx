import { ArrowRight, Building2, Check, Eye, MapPinned, Sparkles, Users } from './common/Icons'
import Brand from './common/Brand'

export default function AccessPortal({ onManager, onCitizen }) {
  return (
    <main className="min-h-screen bg-forest-950 text-white">
      <div className="mx-auto flex min-h-screen max-w-[1500px] flex-col px-5 pb-6 pt-5 sm:px-8 sm:pt-7 lg:px-12">
        <header className="flex items-center justify-between">
          <Brand inverse />
          <span className="hidden rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-white/70 sm:inline-flex">
            ClimatonBrasil 2026
          </span>
        </header>

        <div className="grid flex-1 items-center gap-12 py-12 lg:grid-cols-[1.05fr_0.95fr] lg:gap-20 lg:py-16">
          <section className="relative">
            <div className="pointer-events-none absolute -left-48 top-0 h-[430px] w-[430px] rounded-full border border-mint-300/10" />
            <div className="pointer-events-none absolute -left-24 top-20 h-[300px] w-[300px] rounded-full border border-mint-300/10" />
            <div className="relative">
              <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-mint-300/20 bg-mint-300/10 px-3 py-1.5 text-xs font-semibold text-mint-300">
                <Sparkles size={14} /> Dados que orientam ação
              </div>
              <h1 className="max-w-3xl font-display text-4xl font-extrabold leading-[1.05] tracking-[-0.055em] sm:text-6xl lg:text-[68px]">
                O clima muda.<br /><span className="text-mint-300">As cidades também.</span>
              </h1>
              <p className="mt-6 max-w-xl text-base leading-7 text-white/65 sm:text-lg">
                Inteligência climática que transforma dados complexos em prioridades claras,
                ações coordenadas e transparência para todos.
              </p>
              <div className="mt-9 grid max-w-xl gap-3 text-sm text-white/75 sm:grid-cols-3">
                {[[MapPinned, 'Mapa climático'], [Sparkles, 'Prioridade explicável'], [Eye, 'Ação transparente']].map(([Icon, label]) => (
                  <div key={label} className="flex items-center gap-2">
                    <span className="grid h-8 w-8 place-items-center rounded-lg bg-white/[0.07] text-mint-300"><Icon size={16} /></span>
                    {label}
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className="rounded-[30px] border border-white/10 bg-white/[0.055] p-4 shadow-2xl backdrop-blur-xl sm:p-6">
            <div className="mb-5 px-1">
              <p className="eyebrow !text-mint-300">Comece por aqui</p>
              <h2 className="mt-2 font-display text-2xl font-bold tracking-tight">Como você quer acessar?</h2>
            </div>
            <button onClick={onCitizen} className="group w-full rounded-2xl bg-mint-300 p-5 text-left text-forest-950 transition hover:-translate-y-0.5 hover:bg-[#9be5c1]">
              <div className="flex items-start gap-4">
                <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-forest-950 text-mint-300"><Users size={22} /></span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2"><h3 className="font-display text-lg font-bold">Sou cidadão</h3><ArrowRight size={20} className="transition group-hover:translate-x-1" /></div>
                  <p className="mt-1 text-sm leading-5 text-forest-800">Consulte casos institucionais aprovados para transparência pública.</p>
                  <span className="mt-3 inline-flex items-center gap-1.5 text-xs font-bold"><Check size={14} /> Sem cadastro</span>
                </div>
              </div>
            </button>
            <button onClick={onManager} className="group mt-3 w-full rounded-2xl border border-white/[0.12] bg-white/[0.065] p-5 text-left transition hover:-translate-y-0.5 hover:bg-white/10">
              <div className="flex items-start gap-4">
                <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-white/10 text-mint-300"><Building2 size={22} /></span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2"><h3 className="font-display text-lg font-bold">Sou gestor público</h3><ArrowRight size={20} className="text-mint-300 transition group-hover:translate-x-1" /></div>
                  <p className="mt-1 text-sm leading-5 text-white/60">Priorize ocorrências e conduza planos de ação com apoio inteligente.</p>
                  <span className="mt-3 inline-flex items-center gap-1.5 text-xs font-bold text-mint-300">Acesso institucional</span>
                </div>
              </div>
            </button>
            <p className="mt-4 text-center text-[11px] leading-4 text-white/35">Dados fornecidos exclusivamente pela API ClimatonBrasil</p>
          </section>
        </div>
      </div>
    </main>
  )
}
