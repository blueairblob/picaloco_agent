import { CircleAlert, CircleCheck, X } from 'lucide-react'
import { useEffect } from 'react'
import type { Toast } from '../lib/store'

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: number) => void }) {
  useEffect(() => {
    const t = setTimeout(() => onDismiss(toast.id), toast.tone === 'error' ? 8000 : 4000)
    return () => clearTimeout(t)
  }, [toast, onDismiss])
  const Icon = toast.tone === 'ok' ? CircleCheck : CircleAlert
  return (
    <div role="status" className="flex items-start gap-2 rounded-xl border border-border bg-surface px-3.5 py-2.5 text-[13px] shadow-lg">
      <Icon size={16} className={`mt-0.5 shrink-0 ${toast.tone === 'ok' ? 'text-success' : 'text-danger'}`} />
      <span className="flex-1">{toast.text}</span>
      <button type="button" aria-label="Dismiss" onClick={() => onDismiss(toast.id)} className="text-muted hover:text-foreground">
        <X size={14} />
      </button>
    </div>
  )
}

export function Toasts({ toasts, onDismiss }: { toasts: Toast[]; onDismiss: (id: number) => void }) {
  return (
    <div className="fixed right-4 bottom-4 z-50 grid w-80 gap-2">
      {toasts.map((t) => (
        <ToastItem key={t.id} toast={t} onDismiss={onDismiss} />
      ))}
    </div>
  )
}
