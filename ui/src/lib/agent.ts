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

/** Resolves once pywebview has injected its API, or quickly in a plain browser (dev/tests),
 *  where the mock backend is used instead. */
export function agentReady(timeoutMs = 1500): Promise<void> {
  if (window.pywebview?.api) return Promise.resolve()
  return new Promise((resolve) => {
    const done = () => resolve()
    window.addEventListener('pywebviewready', done, { once: true })
    setTimeout(done, timeoutMs)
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
      const real = window.pywebview?.api
      if (real) return real[SNAKE[name]](...args)
      return (mockAgent[name] as (...a: unknown[]) => Promise<unknown>)(...args)
    },
  ]),
) as unknown as AgentApi
