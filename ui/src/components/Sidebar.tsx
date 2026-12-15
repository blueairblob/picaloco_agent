import { CircleCheck, CircleHelp, CircleX, Database, Image, Info, KeyRound, Loader2, RefreshCw } from 'lucide-react'
import type { ComponentType, ReactNode } from 'react'
import { connBadge, type Page } from '../lib/gating'
import type { Connections, Theme } from '../lib/types'
import { ThemeMenu } from './ThemeMenu'

type Props = {
  page: Page
  onNavigate: (p: Page) => void
  connections: Connections
  busy: boolean
  registered: boolean
  theme: Theme
  onThemeChange: (t: Theme) => void
}

const ITEMS: { page: Page; label: string; icon: ComponentType<{ size?: number }> }[] = [
  { page: 'sync', label: 'Sync', icon: RefreshCw },
  { page: 'images', label: 'Images', icon: Image },
  { page: 'connections', label: 'Connections', icon: Database },
  { page: 'registration', label: 'Registration', icon: KeyRound },
  { page: 'about', label: 'About', icon: Info },
]

function Badge({ page, connections, busy, registered }: Pick<Props, 'connections' | 'busy' | 'registered'> & { page: Page }) {
  // lucide icons are aria-hidden by default, so the label sits on a wrapping span.
  const mark = (label: string, icon: ReactNode) => (
    <span className="ml-auto inline-flex" role="img" aria-label={label}>
      {icon}
    </span>
  )
  if (page === 'sync' && busy) return mark('Running', <Loader2 size={14} className="animate-spin text-muted" />)
  if (page === 'connections') {
    const b = connBadge(connections)
    if (b === 'ok') return mark('Connections: all OK', <CircleCheck size={14} className="text-success" />)
    if (b === 'bad') return mark('Connections: problems', <CircleX size={14} className="text-danger" />)
    return mark('Connections: not tested', <CircleHelp size={14} className="text-muted" />)
  }
  if (page === 'registration' && !registered)
    return mark('Registration needed', <span className="h-2 w-2 rounded-full bg-warning" />)
  return null
}

export function Sidebar(props: Props) {
  const { page, onNavigate, theme, onThemeChange } = props
  return (
    <nav className="flex w-[160px] shrink-0 flex-col border-r border-border bg-surface p-2.5" aria-label="Main">
      <div className="mb-3 flex items-center gap-2 px-2 pt-1">
        <div className="grid h-7 w-7 place-items-center rounded-lg bg-accent text-sm font-bold text-accent-foreground">P</div>
        <div className="app-title text-sm leading-tight font-semibold">Picaloco<br />Agent</div>
      </div>
      <div className="grid gap-0.5">
        {ITEMS.map(({ page: p, label, icon: Icon }) => {
          const active = p === page
          return (
            <button
              key={p}
              type="button"
              aria-current={active ? 'page' : undefined}
              onClick={() => onNavigate(p)}
              className={`flex items-center gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors ${
                active ? 'bg-nav-active font-semibold text-accent' : 'font-medium text-foreground hover:bg-nav-active/60'
              }`}
            >
              <Icon size={16} />
              {label}
              <Badge {...props} page={p} />
            </button>
          )
        })}
      </div>
      <div className="mt-auto border-t border-border pt-2.5">
        <ThemeMenu theme={theme} onChange={onThemeChange} />
      </div>
    </nav>
  )
}
