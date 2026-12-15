import { vi } from 'vitest'
import type { AgentStore } from './lib/store'
import type { AgentState, ConnState } from './lib/types'

const ok: ConnState = { ok: true, detail: 'fine' }

export function fakeState(over: Partial<AgentState> = {}): AgentState {
  return {
    version: '0.3.0',
    config: { fmp_database: 'RATcatalogue', fmp_user: 'train', fmp_pwd: 'pw', fmp_dsn: 'rat' },
    theme: 'system',
    configured: true,
    registered: true,
    storage_access: true,
    busy: false,
    connections: { filemaker: ok, odbc: ok, supabase: ok },
    ...over,
  }
}

export function fakeStore(over: Partial<AgentStore> = {}, state: Partial<AgentState> = {}): AgentStore {
  return {
    state: fakeState(state),
    log: [],
    logStart: 0,
    startupError: null,
    status: null,
    toasts: [],
    debug: false,
    registration: null,
    refresh: vi.fn(),
    toast: vi.fn(),
    dismissToast: vi.fn(),
    setDebug: vi.fn(),
    setTheme: vi.fn(),
    ...over,
  } as AgentStore
}
