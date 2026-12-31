import { LayoutGrid, X } from 'lucide-react'

export function Brand({ close, busy }: { close?: () => void; busy?: boolean }) {
  return (
    <>
      <div className="brand">
        <img src="/mark.svg" alt="" />
        <div>
          BlueDamLab
          <small>Cloud Defense Lab</small>
        </div>
        {close && (
          <button aria-label="Close menu" className="mobile" onClick={close}>
            <X />
          </button>
        )}
      </div>
      {close && (
        <a className="all-incidents" tabIndex={busy ? -1 : 0} href={busy ? undefined : '/'} aria-disabled={busy}>
          <LayoutGrid /> All incidents
        </a>
      )}
    </>
  )
}
