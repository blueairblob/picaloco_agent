import { useEffect, useRef } from 'react'
import { Button } from './ui'

type Props = {
  title: string
  body: string
  confirmLabel: string
  onConfirm: () => void
  onCancel: () => void
}

/** In-page modal (not a native dialog) so it follows the chosen theme. */
export function ConfirmDialog({ title, body, confirmLabel, onConfirm, onCancel }: Props) {
  const cancelRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    cancelRef.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onCancel()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onCancel])

  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/40 p-6">
      <div role="dialog" aria-modal="true" aria-labelledby="confirm-title"
        className="w-full max-w-md rounded-[var(--radius)] border border-border bg-surface p-5 shadow-xl">
        <h2 id="confirm-title" className="page-title mb-2 text-base font-bold">{title}</h2>
        <p className="text-[13px] whitespace-pre-line text-foreground">{body}</p>
        <div className="mt-5 flex justify-end gap-2">
          <button ref={cancelRef} type="button" onClick={onCancel}
            className="rounded-xl border border-border bg-surface px-3.5 py-2 text-[13px] font-semibold hover:bg-nav-active">
            Cancel
          </button>
          <Button variant="primary" onClick={onConfirm}>{confirmLabel}</Button>
        </div>
      </div>
    </div>
  )
}
