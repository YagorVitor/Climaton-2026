import { Leaf } from 'lucide-react'

export default function Brand({ inverse = false }) {
  return (
    <div className="flex items-center gap-2.5" aria-label="Écodados">
      <span
        className={`grid h-9 w-9 place-items-center rounded-xl ${
          inverse ? 'bg-mint-300 text-forest-950' : 'bg-forest-900 text-mint-300'
        }`}
      >
        <Leaf size={18} strokeWidth={2.5} />
      </span>
      <span
        className={`font-display text-[19px] font-extrabold tracking-[-0.04em] ${
          inverse ? 'text-white' : 'text-forest-950'
        }`}
      >
        éco<span className={inverse ? 'text-mint-300' : 'text-mint-600'}>dados</span>
      </span>
    </div>
  )
}
