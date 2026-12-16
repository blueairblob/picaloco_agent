import { allConnected, connBadge, startPage, syncDisabledReason, checkDisabledReason } from './gating'
import type { AgentState, Connections, ConnState } from './types'

const ok: ConnState = { ok: true, detail: '' }
const bad: ConnState = { ok: false, detail: 'x' }
const unk: ConnState = { ok: null, detail: '' }
const conns = (f = ok, o = ok, s = ok): Connections => ({ filemaker: f, odbc: o, supabase: s })

const base = (over: Partial<AgentState> = {}): AgentState => ({
  version: '0.3.0',
  config: { fmp_database: 'DB', fmp_user: 'u', fmp_pwd: '', fmp_dsn: 'rat' },
  theme: 'system',
  configured: true,
  registered: true,
  storage_access: true,
  busy: false,
  connections: conns(),
  ...over,
})

test('connBadge covers ok / bad / unknown', () => {
  expect(connBadge(conns())).toBe('ok')
  expect(connBadge(conns(ok, bad, unk))).toBe('bad')
  expect(connBadge(conns(ok, unk, ok))).toBe('unknown')
  expect(allConnected(conns(ok, unk, ok))).toBe(false)
})

test('startPage opens Connections on a fresh install, else Sync', () => {
  expect(startPage(base({ registered: false, configured: false }))).toBe('connections')
  expect(startPage(base({ registered: false }))).toBe('sync')
  expect(startPage(base({ configured: false }))).toBe('sync')
  expect(startPage(base())).toBe('sync')
})

test('syncDisabledReason: connections first, then registration, else null', () => {
  expect(syncDisabledReason(base({ connections: conns(bad) }))).toBe(
    'Fix connection problems on the Connections page first.',
  )
  expect(syncDisabledReason(base({ registered: false }))).toBe(
    'Registration key required -- set one on the Registration page.',
  )
  expect(syncDisabledReason(base())).toBeNull()
})

test('checkDisabledReason only cares about connections', () => {
  expect(checkDisabledReason(base({ registered: false }))).toBeNull()
  expect(checkDisabledReason(base({ connections: conns(unk) }))).toBe(
    'Fix connection problems on the Connections page first.',
  )
})
