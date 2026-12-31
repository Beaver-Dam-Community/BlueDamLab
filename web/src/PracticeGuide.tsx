import { useId, useLayoutEffect, useRef, type ReactNode, type RefObject } from 'react'
import { X } from 'lucide-react'
import { isDemo } from './visitStorage'
import './practiceGuide.css'

type Props = {
  dialog: RefObject<HTMLDialogElement | null>
  title: string
  question: string
  tip: string
  breakdown: string
  rubric: readonly (readonly [label: string, points: number, description: string])[]
  notice?: string
  children?: ReactNode
}

// A new result can wrap onto a second line in a narrow, scrollable guide.
export function SampleResult({ children }: { children: string }) {
  const result = useRef<HTMLParagraphElement>(null)
  useLayoutEffect(() => {
    if (result.current?.getClientRects().length) result.current.scrollIntoView({ block: 'nearest' })
  }, [children])
  return <p role="status" ref={result}>{children}</p>
}

export function PracticeExample({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="practice-example" onToggle={event => {
      if (event.currentTarget.open) event.currentTarget.scrollIntoView({ block: 'nearest' })
    }}>
      <summary>{title}</summary>
      <div className="sample-preview">{children}</div>
    </details>
  )
}

// Keep guidance separate from action confirmations. Opening a guide never prepares a write.
export function PracticeGuide({ dialog, title, question, tip, breakdown, rubric, notice, children }: Props) {
  const id = useId()
  const close = () => dialog.current?.close()
  return (
    <dialog
      ref={dialog}
      className="practice-guide"
      aria-labelledby={id}
    >
      <div className="row">
        <h2 id={id}>{title}</h2>
        <button aria-label="Close guide" onClick={close}><X /></button>
      </div>
      <div className="practice-scroll" data-scroll-start role="region" tabIndex={0} aria-label="Practice tips and scoring">
        <div className="practice-tip">
          <b>{question}</b>
          <p>{tip}</p>
        </div>
        {children}
        <h3>{breakdown} · 100 points</h3>
        <dl>
          {rubric.map(([label, points, text]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{points} points</dd>
              <dd>{text}</dd>
            </div>
          ))}
        </dl>
        <small>{notice ?? (isDemo
          ? 'Temporary demo. Download reports before restarting or stopping the demo.'
          : 'Local practice saves each change on this device. Check again after an edit.')}</small>
      </div>
      <div className="group"><button className="primary" onClick={close}>Back to case</button></div>
    </dialog>
  )
}
