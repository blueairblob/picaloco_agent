import { allConnected } from '../lib/gating'
import type { Connections } from '../lib/types'

export function StatusPill({ connections, onShowDetails }: { connections: Connections; onShowDetails: () => void }) {
  const states = Object.values(connections).map((c) => c.ok)
  const pill = 'inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold'
  const dot = <span className="h-1.5 w-1.5 rounded-full bg-current" />
  if (allConnected(connections))
    return <span className={`${pill} bg-success/12 text-success`}>{dot}All connected</span>
  if (states.some((s) => s === false))
    return (
      <button type="button" onClick={onShowDetails} className={`${pill} bg-danger/12 text-danger hover:bg-danger/20`}>
        {dot}Problems — see details
      </button>
    )
  return <span className={`${pill} bg-muted/12 text-muted`}>{dot}Not all connections tested yet</span>
}
