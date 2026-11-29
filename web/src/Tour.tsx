import { useCallback, useEffect, useRef, useState } from 'react'

// Shown once per browser: completing or skipping stores a flag. If storage is blocked the tour still works, it just may show again.
const KEY = 'batch-ao-tour-done'
const seen = () => { try { return localStorage.getItem(KEY) === '1' } catch { return false } }
const remember = () => { try { localStorage.setItem(KEY, '1') } catch { /* ignore */ } }

interface Step { target?: string; title: string; text: string }
const STEPS: Step[] = [
  { title: 'Welcome', text: 'A 30-second look at what you can do here. You can skip it at any time.' },
  { target: 'tiles', title: 'The fleet at a glance', text: 'These tiles sum up the fleet right now: trucks live, poor roads and deliveries at risk.' },
  { target: 'map', title: 'The road map', text: 'Each road is coloured from good to poor. Click a road to see why.' },
  { target: 'tabs', title: 'More detail', text: 'Use the tabs for roads, hazards, routes, deliveries and alerts.' },
]

const CARD_W = 320
const CARD_H = 190
const find = (t?: string) => (t ? document.querySelector<HTMLElement>(`[data-tour="${t}"]`) : null)

export function Tour() {
  const [open, setOpen] = useState(() => !seen())
  const [i, setI] = useState(0)
  const [rect, setRect] = useState<DOMRect | null>(null)
  const next = useRef<HTMLButtonElement>(null)
  const step = STEPS[i]
  const last = i === STEPS.length - 1

  const finish = useCallback(() => { remember(); setOpen(false) }, [])

  useEffect(() => {
    if (!open) return
    find(step.target)?.scrollIntoView({ block: 'nearest' })
    const measure = () => setRect(find(step.target)?.getBoundingClientRect() ?? null)
    measure()
    const id = setInterval(measure, 400) // targets can appear late, after data loads
    window.addEventListener('resize', measure)
    window.addEventListener('scroll', measure, true)
    return () => { clearInterval(id); window.removeEventListener('resize', measure); window.removeEventListener('scroll', measure, true) }
  }, [open, step])

  useEffect(() => {
    if (!open) return
    next.current?.focus()
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') finish() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, i, finish])

  if (!open) return null

  const vw = window.innerWidth, vh = window.innerHeight
  let card: React.CSSProperties = { top: Math.max(12, (vh - CARD_H) / 2), left: Math.max(12, (vw - CARD_W) / 2) }
  if (rect) {
    const left = Math.min(Math.max(12, rect.left), Math.max(12, vw - CARD_W - 12))
    const below = rect.bottom + 12, above = rect.top - CARD_H - 12
    const top = below + CARD_H <= vh ? below : above >= 12 ? above : vh - CARD_H - 12 // big target: dock at the bottom
    card = { top, left }
  }

  return (
    <div className="tour" role="dialog" aria-modal="true" aria-labelledby="tour-title">
      <div className={`tour-dim${rect ? '' : ' tour-dim-solid'}`} onClick={(e) => e.stopPropagation()} />
      {rect && <div className="tour-spot" style={{ top: rect.top - 6, left: rect.left - 6, width: rect.width + 12, height: rect.height + 12 }} />}
      <div className="tour-card" style={card}>
        <p className="tour-count sub">{i + 1} of {STEPS.length}</p>
        <h2 id="tour-title">{step.title}</h2>
        <p>{step.text}</p>
        <div className="tour-actions">
          <button className="link" onClick={finish}>Skip</button>
          <button className="btn tour-next" ref={next} onClick={() => (last ? finish() : setI(i + 1))}>{last ? 'Got it' : 'Next'}</button>
        </div>
      </div>
    </div>
  )
}
