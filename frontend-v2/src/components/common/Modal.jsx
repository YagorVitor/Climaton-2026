import { X } from './Icons'
import { useEffect, useRef } from 'react'
import { createPortal } from 'react-dom'
import { motion, useAnimationControls, useReducedMotion } from 'motion/react'

export default function Modal({ open, title, children, onClose, wide = false }) {
  const dialog = useRef(null)
  const close = useRef(onClose)
  const controls = useAnimationControls()
  const reduced = useReducedMotion()
  const closing = useRef(false)
  close.current = onClose
  const dismiss = async () => {
    if (closing.current) return
    closing.current = true
    await controls.start('exit')
    close.current()
  }
  const dismissRef = useRef(dismiss)
  dismissRef.current = dismiss
  useEffect(() => {
    if (!open) return undefined
    closing.current = false
    controls.start('visible')
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const previousFocus = document.activeElement
    dialog.current?.focus()
    const closeOnEscape = (event) => {
      if (event.key === 'Escape') dismissRef.current()
      if (event.key !== 'Tab') return
      const focusable = [...dialog.current.querySelectorAll('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), summary, [tabindex="0"]')].filter((element) => element.getClientRects().length)
      const first = focusable[0]; const last = focusable.at(-1)
      if (!first) { event.preventDefault(); dialog.current.focus(); return }
      if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog.current)) {
        event.preventDefault(); last.focus()
      } else if (!event.shiftKey && (document.activeElement === last || document.activeElement === dialog.current)) {
        event.preventDefault(); first.focus()
      }
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => {
      document.body.style.overflow = previous
      window.removeEventListener('keydown', closeOnEscape)
      previousFocus?.focus()
    }
  }, [open, controls])
  if (!open) return null
  return createPortal(
    <motion.div initial="hidden" animate={controls} variants={{ hidden: { opacity: 0 }, visible: { opacity: 1 }, exit: { opacity: 0, transition: { duration: 0.16 } } }} className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) dismiss() }}>
      <motion.section initial="hidden" animate={controls} variants={{ hidden: { opacity: 0, y: reduced ? 0 : 22, scale: reduced ? 1 : 0.98 }, visible: { opacity: 1, y: 0, scale: 1 }, exit: { opacity: 0, y: reduced ? 0 : 12, transition: { duration: 0.16 } } }} ref={dialog} tabIndex={-1} className={`modal ${wide ? 'modal--wide' : ''}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="modal__header"><strong>{title}</strong><button onClick={dismiss} aria-label="Fechar"><X size={20} /></button></header>
        <div className="modal__body">{children}</div>
      </motion.section>
    </motion.div>,
    document.body,
  )
}
