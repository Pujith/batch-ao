import { useCallback, useEffect, useRef, useState } from 'react'

// Shown once per browser: finishing or skipping stores a flag. If storage is blocked the tour still works, it may just show again.
const KEY = 'batch-ao-driver-tour-done'
const seen = () => { try { return localStorage.getItem(KEY) === '1' } catch { return false } }
const remember = () => { try { localStorage.setItem(KEY, '1') } catch { /* ignore */ } }

interface Step { target?: string; title: string; text: string }
const STEPS: Step[] = [
  { title: 'Welcome, driver', text: 'A quick look at this screen. You can skip it at any time.' },
  { target: 'vehicle', title: 'Your vehicle', text: 'Pick your truck here. Only trucks that are sending data are listed.' },
  { target: 'status', title: 'Warnings first', text: 'This top card warns you about a bad road ahead and about delivery delays. Check it first.' },
  { target: 'road', title: 'Road ahead', text: 'Your route, coloured from good to poor. The black marker is where you are.' },
  { target: 'truck', title: 'Your truck', text: 'Your speed, your current road and when the data last updated.' },
]

const find = (t?: string) => (t ? document.querySelector<HTMLElement>(`[data-tour="${t}"]`) : null)

/** Mobile layout: the card is a bottom sheet, the highlighted part is scrolled to the top of the screen above it. */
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
    document.body.style.paddingBottom = '280px' // room to scroll the last card above the sheet
    return () => { document.body.style.paddingBottom = '' }
  }, [open])

  useEffect(() => {
    if (!open) return
    find(step.target)?.scrollIntoView({ block: 'start' })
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

  return (
    <div className="tour" role="dialog" aria-modal="true" aria-labelledby="tour-title">
      <div className={`tour-dim${rect ? '' : ' tour-dim-solid'}`} />
      {rect && <div className="tour-spot" style={{ top: rect.top - 6, left: rect.left - 6, width: rect.width + 12, height: rect.height + 12 }} />}
      <div className="tour-card">
        <p className="tour-count sub">{i + 1} of {STEPS.length}</p>
        <h2 id="tour-title">{step.title}</h2>
        <p>{step.text}</p>
        <div className="tour-actions">
          <button className="tour-skip" onClick={finish}>Skip</button>
          <button className="btn tour-next" ref={next} onClick={() => (last ? finish() : setI(i + 1))}>{last ? 'Got it' : 'Next'}</button>
        </div>
      </div>
    </div>
  )
}
