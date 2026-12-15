// Mirrors src/bridge.py. Keep the two in step.
export type Theme = 'system' | 'light' | 'dark' | 'bespoke'
export const THEMES: { value: Theme; label: string }[] = [
  { value: 'system', label: 'System' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
  { value: 'bespoke', label: 'Bespoke (RAT)' },
]

export type ConnKey = 'filemaker' | 'odbc' | 'supabase'
export type ConnState = { ok: boolean | null; detail: string }
export type Connections = Record<ConnKey, ConnState>

export type FmConfig = { fmp_database: string; fmp_user: string; fmp_pwd: string; fmp_dsn: string }

export type AgentState = {
  version: string
  config: FmConfig
  theme: Theme
  /** False until FileMaker details have been saved once on this install. */
  configured: boolean
  registered: boolean
  storage_access: boolean
  busy: boolean
  connections: Connections
}

export type Tone = 'running' | 'ok' | 'error'
export type ActionKind = 'check' | 'sync' | 'upload'

export type AgentEvents = {
  connections: Connections
  registration: { ok: boolean; message: string; registered: boolean }
  busy: { busy: boolean; label?: string }
  status: { tone: Tone; text: string }
  log: { line: string }
  toast: { tone: 'ok' | 'error'; text: string }
}
export type AgentEventName = keyof AgentEvents

export type OkMessage = { ok: boolean; message?: string }

export interface AgentApi {
  getState(): Promise<AgentState>
  saveConfig(database: string, user: string, pwd: string, dsn: string): Promise<OkMessage>
  setTheme(theme: Theme): Promise<OkMessage>
  checkOdbc(dsn: string): Promise<Connections>
  setupOdbc(database: string, user: string, pwd: string, dsn: string): Promise<OkMessage>
  testFilemaker(dsn: string, user: string, pwd: string): Promise<void>
  testSupabase(): Promise<void>
  refreshAll(dsn: string, user: string, pwd: string): Promise<void>
  registrationSaved(): Promise<boolean>
  saveRegistrationKey(key: string): Promise<{ status: 'cleared' | 'checking'; message: string }>
  runAction(kind: ActionKind, debug: boolean): Promise<{ started: boolean; reason?: string }>
  imageCacheStats(): Promise<{ count: number; mb: number }>
  clearImageCache(): Promise<void>
  openExportFolder(): Promise<OkMessage>
}
