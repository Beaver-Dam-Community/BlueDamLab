import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react'
import { Menu } from 'lucide-react'
import { Brand } from './Brand'

export function useIncidentMenu() {
  const [open, setOpen] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLElement>(null)

  useLayoutEffect(() => {
    if (open) panel.current?.querySelector<HTMLButtonElement>('.brand button')?.focus()
  }, [open])

  useEffect(() => {
    const narrow = window.matchMedia('(max-width: 980px)')
    // Display changes can blur the disappearing control before the media query
    // fires. Remember its focus owner, but leave unrelated inputs alone.
    let lastFocus = document.activeElement
    const rememberFocus = () => {
      lastFocus = document.activeElement
    }
    const resize = () => {
      const focused = document.activeElement === document.body ? lastFocus : document.activeElement
      if (narrow.matches) {
        if (panel.current?.contains(focused)) trigger.current?.focus()
      } else {
        const wasOpen = panel.current?.getAttribute('aria-modal') === 'true'
        setOpen(false)
        if (wasOpen || focused === trigger.current) {
          panel.current?.querySelector<HTMLButtonElement>('nav [aria-current]')?.focus()
        }
      }
    }
    document.addEventListener('focusin', rememberFocus)
    narrow.addEventListener('change', resize)
    return () => {
      document.removeEventListener('focusin', rememberFocus)
      narrow.removeEventListener('change', resize)
    }
  }, [])

  function dismiss() {
    setOpen(false)
    requestAnimationFrame(() => trigger.current?.focus())
  }

  function goToStep() {
    setOpen(false)
    window.scrollTo(0, 0)
    requestAnimationFrame(() => document.getElementById('main')?.focus({ preventScroll: true }))
  }

  function showDialog(dialog: HTMLDialogElement | null) {
    // Give the modal a visible return target when its original button is about to disappear.
    if (open) dismiss()
    requestAnimationFrame(() => {
      dialog?.showModal()
      // A dialog's toggle event may be delayed or absent on reopen. Reset
      // the scrollable guide after layout so the current tip is in view.
      dialog?.querySelector('[data-scroll-start]')?.scrollTo({ top: 0, behavior: 'instant' })
    })
  }

  const button = (
    <button
      className="mobile"
      aria-label="Open menu"
      aria-controls="incident-menu"
      aria-expanded={open}
      aria-haspopup="dialog"
      ref={trigger}
      onClick={() => setOpen(true)}
    >
      <Menu />
    </button>
  )

  function dialogButton(launch: () => void) {
    return {
      'aria-haspopup': 'dialog' as const,
      onClick(event: MouseEvent<HTMLButtonElement>) {
        // WebKit may leave focus on the page after a pointer click. A
        // desktop dialog should return to its opener. Mobile uses dismiss().
        if (!open) event.currentTarget.focus({ preventScroll: true })
        launch()
      },
    }
  }

  return { open, panel, button, dismiss, goToStep, showDialog, dialogButton }
}

export function IncidentMenu({
  menu,
  busy,
  children,
}: {
  menu: ReturnType<typeof useIncidentMenu>
  busy: boolean
  children: ReactNode
}) {
  function handleKey(e: KeyboardEvent<HTMLElement>) {
    if (!menu.open) return
    if (e.key === 'Escape') {
      e.preventDefault()
      menu.dismiss()
    } else if (e.key === 'Tab') {
      const items = e.currentTarget.querySelectorAll<HTMLElement>('button:enabled, a[href]')
      const first = items[0]
      const last = items[items.length - 1]
      if (document.activeElement === (e.shiftKey ? first : last)) {
        e.preventDefault()
        const target = e.shiftKey ? last : first
        target.focus()
      }
    }
  }

  return (
    <>
      {/* Include this shortcut even when the browser skips links during Tab navigation. */}
      <a className="skip" href="#main" tabIndex={0} inert={menu.open}>
        Skip to case
      </a>
      {menu.open && <div className="backdrop" aria-hidden="true" onClick={menu.dismiss} />}
      <aside
        id="incident-menu"
        ref={menu.panel}
        className={menu.open ? 'visible' : ''}
        role={menu.open ? 'dialog' : undefined}
        aria-modal={menu.open || undefined}
        aria-label="Incident menu"
        onKeyDown={handleKey}
      >
        <Brand close={menu.dismiss} busy={busy} />
        {children}
      </aside>
    </>
  )
}
