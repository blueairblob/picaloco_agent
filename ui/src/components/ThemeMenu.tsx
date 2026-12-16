import { Palette } from 'lucide-react'
import { agent } from '../lib/agent'
import { applyTheme } from '../lib/theme'
import { THEMES, type Theme } from '../lib/types'

export function ThemeMenu({ theme, onChange }: { theme: Theme; onChange: (t: Theme) => void }) {
  return (
    <label className="flex items-center gap-2 px-2 text-xs text-muted">
      <Palette size={14} aria-hidden />
      <span className="sr-only">Theme</span>
      <select
        aria-label="Theme"
        value={theme}
        onChange={(e) => {
          const t = e.target.value as Theme
          applyTheme(t)
          onChange(t)
          void agent.setTheme(t)
        }}
        className="min-w-0 flex-1 rounded-lg border border-border bg-surface px-2 py-1 text-xs text-foreground"
      >
        {THEMES.map((t) => (
          <option key={t.value} value={t.value}>
            {t.label}
          </option>
        ))}
      </select>
    </label>
  )
}
