import { useEffect, useRef } from 'react'
import type { AgentStore } from '../lib/store'

const DEBUG_HINT =
  "Off by default because it floods this log -- a full sync's own image step, and especially " +
  "Upload Images' full-catalog pass, logs a progress update every few rows. Turn on only when you " +
  'need to see that detail.'

function lineClass(line: string) {
  if (line.startsWith('ERROR')) return 'text-red-300'
  if (line.startsWith('---')) return 'text-log-ok'
  return ''
}

/** Status line, progress bar, Debug toggle and the live output -- shared by Sync and Images. */
export function LogPanel({ store }: { store: AgentStore }) {
  const ref = useRef<HTMLDivElement>(null)
  const pinned = useRef(true)

  useEffect(() => {
    const el = ref.current
    if (el && pinned.current) el.scrollTop = el.scrollHeight
  }, [store.log])

  const tone = store.status?.tone
  const toneClass = tone === 'ok' ? 'text-success' : tone === 'error' ? 'text-danger' : 'text-muted'

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="flex items-center gap-3">
        <p className={`text-[13px] font-medium ${toneClass}`}>{store.status?.text ?? 'Idle'}</p>
        <label className="ml-auto flex items-center gap-1.5 text-xs text-muted" title={DEBUG_HINT}>
          <input type="checkbox" checked={store.debug} onChange={(e) => store.setDebug(e.target.checked)} className="accent-[var(--accent)]" />
          Debug (verbose image-export progress)
        </label>
      </div>
      {store.state?.busy && (
        <div role="progressbar" aria-label="Running" className="h-1 overflow-hidden rounded-full bg-border">
          <div className="h-full w-1/3 animate-[slide_1.2s_ease-in-out_infinite] rounded-full bg-accent" />
        </div>
      )}
      <div
        ref={ref}
        role="log"
        aria-label="Output"
        onScroll={(e) => {
          const el = e.currentTarget
          pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24
        }}
        className="min-h-[140px] flex-1 overflow-auto rounded-xl bg-log-bg p-3 font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-log-fg"
      >
        {store.log.length === 0 ? (
          <span className="opacity-60">Output from Check Sync, Sync and Upload Images appears here.</span>
        ) : (
          store.log.map((line, i) => (
            <div key={store.logStart + i} className={lineClass(line)}>
              {line}
            </div>
          ))
        )}
      </div>
    </div>
  )
}
