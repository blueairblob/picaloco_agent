import { Copy, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { Connections } from '../lib/types'
import { Button } from './ui'

const NAMES: [keyof Connections, string][] = [
  ['filemaker', 'FileMaker Pro'],
  ['odbc', 'ODBC'],
  ['supabase', 'Supabase'],
]

export function detailsText(c: Connections): string {
  return NAMES.map(([k, name]) => {
    const glyph = c[k].ok === true ? '✓' : c[k].ok === false ? '✗' : '?'
    return `${glyph} ${name}: ${c[k].detail}`
  }).join('\n\n')
}

/** Selectable text plus an explicit Copy button: real error messages (raw psycopg2 errors etc.)
 *  need to be copied out and sent on -- the old Tk messagebox couldn't do that. */
export function ConnectionDetails({ connections, onClose }: { connections: Connections; onClose: () => void }) {
  const [copied, setCopied] = useState(false)
  const text = detailsText(connections)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/40 p-6">
      <div role="dialog" aria-modal="true" aria-labelledby="details-title"
        className="w-full max-w-lg rounded-[var(--radius)] border border-border bg-surface p-5 shadow-xl">
        <div className="mb-3 flex items-center">
          <h2 id="details-title" className="page-title text-base font-bold">Connection details</h2>
          <button type="button" aria-label="Close details" onClick={onClose} className="ml-auto text-muted hover:text-foreground">
            <X size={16} />
          </button>
        </div>
        <pre className="max-h-72 overflow-auto rounded-xl border border-border bg-background p-3 font-mono text-[12px] whitespace-pre-wrap select-text">
          {text}
        </pre>
        <div className="mt-4 flex justify-between">
          <Button onClick={() => void navigator.clipboard?.writeText(text).then(() => setCopied(true))}>
            <Copy size={14} /> {copied ? 'Copied' : 'Copy to Clipboard'}
          </Button>
          <Button variant="primary" onClick={onClose}>Close</Button>
        </div>
      </div>
    </div>
  )
}
