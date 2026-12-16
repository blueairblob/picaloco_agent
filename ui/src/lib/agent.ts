import type { AgentApi, AgentEventName, AgentEvents } from './types'
import { mockAgent, setMockEmitter } from './mockAgent'

type Listener = <K extends AgentEventName>(name: K, payload: AgentEvents[K]) => void

declare global {
  interface Window {
    pywebview?: { api: Record<string, (...args: unknown[]) => Promise<unknown>> }
    __agent?: { emit: (name: string, payload: unknown) => void }
  }
}

const listeners = new Set<Listener>()

function dispatch(name: string, payload: unknown) {
  for (const l of listeners) l(name as AgentEventName, payload as never)
}

/** Python (src/app.py make_emit) calls window.__agent.emit(name, payload). */
window.__agent = { emit: dispatch }
setMockEmitter(dispatch)

export function onAgentEvent(cb: Listener): () => void {
  listeners.add(cb)
  return () => listeners.delete(cb)
}

/** True once pywebview has injected the real API. pywebview first sets window.pywebview = {api: {}}
 *  and fills the functions in afterwards, so check for a function, not just the object. */
export function bridgeReady(): boolean {
  return typeof window.pywebview?.api?.get_state === 'function'
}

/** The mock backend is for npm run dev / tests only. A real (production) build must never fall back
 *  to it: mock state shown to a volunteer, then saved, would overwrite their real settings. */
const allowMock = () => !import.meta.env.PROD

export const STARTUP_FAILED = 'The agent backend did not start. Close Picaloco Agent and open it again.'

/** Resolves once the real API is available.
 *  - Production: waits for it, and rejects after timeoutMs (default 20 s) -- never uses the mock.
 *  - Dev/tests: resolves after timeoutMs (default 1.5 s) to use the mock; if the real API turns up
 *    later anyway, onLate is called once so the caller can reload state from it. */
export function agentReady({ timeoutMs, onLate }: { timeoutMs?: number; onLate?: () => void } = {}): Promise<void> {
  const prod = !allowMock()
  const limit = timeoutMs ?? (prod ? 20000 : 1500)
  if (bridgeReady()) return Promise.resolve()
  return new Promise((resolve, reject) => {
    let settled = false
    const finish = (ok: boolean) => {
      if (settled) return
      settled = true
      clearInterval(poll)
      clearTimeout(timer)
      window.removeEventListener('pywebviewready', check)
      if (ok) resolve()
      else if (prod) reject(new Error(STARTUP_FAILED))
      else {
        resolve() // dev: fall back to the mock
        if (onLate) {
          const late = () => {
            if (bridgeReady()) {
              window.removeEventListener('pywebviewready', late)
              onLate()
            }
          }
          window.addEventListener('pywebviewready', late)
        }
      }
    }
    const check = () => bridgeReady() && finish(true)
    window.addEventListener('pywebviewready', check)
    const poll = setInterval(check, 100)
    const timer = setTimeout(() => finish(false), limit)
  })
}

const SNAKE: Record<keyof AgentApi, string> = {
  getState: 'get_state',
  saveConfig: 'save_config',
  setTheme: 'set_theme',
  checkOdbc: 'check_odbc',
  setupOdbc: 'setup_odbc',
  testFilemaker: 'test_filemaker',
  testSupabase: 'test_supabase',
  refreshAll: 'refresh_all',
  registrationSaved: 'registration_saved',
  saveRegistrationKey: 'save_registration_key',
  runAction: 'run_action',
  imageCacheStats: 'image_cache_stats',
  clearImageCache: 'clear_image_cache',
  openExportFolder: 'open_export_folder',
}

/** Each call goes to the real Python bridge when running inside pywebview, else to the mock. */
export const agent = Object.fromEntries(
  (Object.keys(SNAKE) as (keyof AgentApi)[]).map((name) => [
    name,
    (...args: unknown[]) => {
      if (bridgeReady()) return window.pywebview!.api[SNAKE[name]](...args)
      if (allowMock()) return (mockAgent[name] as (...a: unknown[]) => Promise<unknown>)(...args)
      return Promise.reject(new Error('Agent backend not ready'))
    },
  ]),
) as unknown as AgentApi
