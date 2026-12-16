// In-memory stand-in for src/bridge.py, used whenever the UI runs in a plain browser
// (npm run dev in WSL, and the unit tests). Lets every page be clicked through without
// FileMaker, Supabase or Windows.
import type { AgentApi, AgentState, ConnKey } from './types'

let emit: (name: string, payload: unknown) => void = () => {}
export function setMockEmitter(fn: typeof emit) {
  emit = fn
}

const state: AgentState = {
  version: '0.3.0-dev',
  config: { fmp_database: 'RATcatalogue', fmp_user: 'train', fmp_pwd: '', fmp_dsn: 'rat' },
  theme: 'system',
  configured: true,
  registered: false,
  storage_access: false,
  busy: false,
  connections: {
    filemaker: { ok: null, detail: 'Not tested' },
    odbc: { ok: null, detail: 'Not checked' },
    supabase: { ok: null, detail: 'Not tested' },
  },
}
let regKey = ''

const later = (ms: number, fn: () => void) => setTimeout(fn, ms)
const snapshot = () => structuredClone(state.connections)
function setConn(key: ConnKey, ok: boolean | null, detail: string) {
  state.connections[key] = { ok, detail }
  emit('connections', snapshot())
}

export const mockAgent: AgentApi = {
  async getState() {
    return structuredClone(state)
  },
  async saveConfig(database, user, pwd, dsn) {
    state.config = { fmp_database: database.trim(), fmp_user: user.trim(), fmp_pwd: pwd, fmp_dsn: dsn.trim() || 'rat' }
    return { ok: true, message: 'FileMaker connection details saved.' }
  },
  async setTheme(theme) {
    state.theme = theme
    return { ok: true }
  },
  async checkOdbc(dsn) {
    setConn('odbc', true, `DSN "${dsn || 'rat'}" -> Database=${state.config.fmp_database}, Server=localhost`)
    return snapshot()
  },
  async setupOdbc(database, user, pwd, dsn) {
    if (!database.trim()) return { ok: false, message: 'Enter the FileMaker Database Name first.' }
    await mockAgent.saveConfig(database, user, pwd, dsn)
    await mockAgent.checkOdbc(dsn)
    return { ok: true, message: `DSN "${dsn || 'rat'}" created/updated.` }
  },
  async testFilemaker() {
    setConn('filemaker', null, 'Testing…')
    later(600, () => setConn('filemaker', true, 'Connected to RATcatalogue (mock)'))
  },
  async testSupabase() {
    setConn('supabase', null, 'Testing…')
    later(600, () =>
      state.registered
        ? setConn('supabase', true, 'Connected (picaloco_agent.default@mock)')
        : setConn('supabase', false, 'No registration key configured, and no local dev fallback available'),
    )
  },
  async refreshAll(dsn, user, pwd) {
    await mockAgent.testFilemaker(dsn, user, pwd)
    await mockAgent.checkOdbc(dsn)
    await mockAgent.testSupabase()
  },
  async registrationSaved() {
    return state.registered
  },
  async saveRegistrationKey(key) {
    regKey = key.trim()
    if (!regKey) {
      state.registered = state.storage_access = false
      return { status: 'cleared', message: 'Key cleared.' }
    }
    state.registered = state.storage_access = true
    later(500, () => {
      const ok = regKey !== 'bad'
      emit('registration', {
        ok,
        message: ok ? '✓ Key accepted.' : '⚠ Registration key rejected: unknown key',
        registered: true,
      })
    })
    return { status: 'checking', message: 'Checking key...' }
  },
  async runAction(kind) {
    if (state.busy) return { started: false, reason: 'Already running.' }
    const label = { check: 'Check Sync', sync: 'Sync', upload: 'Upload Images' }[kind]
    state.busy = true
    emit('busy', { busy: true, label })
    emit('status', { tone: 'running', text: `⏳ Running ${label}...` })
    emit('log', { line: `--- ${label} starting ---` })
    const lines = [
      'Scanning FileMaker for changes since last sync…',
      '12 new, 3 changed rows',
      'Loading into Supabase…',
      'Verifying 15 rows…',
      'Uploading 15 images…',
    ]
    lines.forEach((line, i) => later(250 * (i + 1), () => emit('log', { line })))
    later(250 * (lines.length + 1), () => {
      emit('log', { line: '--- finished (exit 0) ---' })
      emit('status', {
        tone: 'ok',
        text:
          kind === 'check'
            ? '✓ Check complete — 15 row(s) would sync'
            : kind === 'upload'
              ? '✓ Finished — up to date, nothing to upload'
              : '✓ Finished — 15 row(s) synced (3 real change(s))',
      })
      state.busy = false
      emit('busy', { busy: false })
    })
    return { started: true }
  },
  async imageCacheStats() {
    return { count: 132, mb: 48 }
  },
  async clearImageCache() {
    later(400, () => emit('toast', { tone: 'ok', text: 'Freed 48 MB.' }))
  },
  async openExportFolder() {
    return { ok: true }
  },
}
