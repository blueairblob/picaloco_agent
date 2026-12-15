// Which buttons are allowed when -- the same gates the old Tkinter window had
// (Action tab disabled until all three connections pass; Sync/Upload also need a key).
import type { AgentState, Connections } from './types'

export type Page = 'sync' | 'images' | 'connections' | 'registration' | 'about'

export const CONNECTIONS_REASON = 'Fix connection problems on the Connections page first.'
export const REGISTRATION_REASON = 'Registration key required -- set one on the Registration page.'

export function allConnected(c: Connections): boolean {
  return c.filemaker.ok === true && c.odbc.ok === true && c.supabase.ok === true
}

export function connBadge(c: Connections): 'ok' | 'bad' | 'unknown' {
  const states = [c.filemaker.ok, c.odbc.ok, c.supabase.ok]
  if (states.some((s) => s === false)) return 'bad'
  if (states.every((s) => s === true)) return 'ok'
  return 'unknown'
}

export function startPage(s: AgentState): Page {
  return !s.registered && !s.config.fmp_database ? 'connections' : 'sync'
}

export function checkDisabledReason(s: AgentState): string | null {
  return allConnected(s.connections) ? null : CONNECTIONS_REASON
}

export function syncDisabledReason(s: AgentState): string | null {
  return checkDisabledReason(s) ?? (s.registered ? null : REGISTRATION_REASON)
}
