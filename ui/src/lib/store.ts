import { useCallback, useEffect, useReducer } from 'react'
import { agent, agentReady, onAgentEvent } from './agent'
import { applyTheme } from './theme'
import type { AgentEvents, AgentEventName, AgentState, Theme, Tone } from './types'

export const LOG_LIMIT = 5000

export type Toast = { id: number; tone: 'ok' | 'error'; text: string }

export type Store = {
  state: AgentState | null
  log: string[]
  /** How many lines have been dropped off the front of log -- gives each line a stable key. */
  logStart: number
  startupError: string | null
  status: { tone: Tone; text: string } | null
  toasts: Toast[]
  debug: boolean
  registration: { ok: boolean; message: string } | null
}

type Action =
  | { type: 'state'; state: AgentState }
  | { type: 'event'; name: AgentEventName; payload: AgentEvents[AgentEventName] }
  | { type: 'toast'; tone: 'ok' | 'error'; text: string }
  | { type: 'dismiss'; id: number }
  | { type: 'debug'; value: boolean }
  | { type: 'theme'; theme: Theme }
  | { type: 'startupError'; message: string }

let toastId = 0

export const initialStore: Store = {
  state: null, log: [], logStart: 0, startupError: null, status: null, toasts: [], debug: false, registration: null,
}

export function reducer(s: Store, a: Action): Store {
  switch (a.type) {
    case 'state':
      return { ...s, state: a.state }
    case 'toast':
      return { ...s, toasts: [...s.toasts, { id: ++toastId, tone: a.tone, text: a.text }] }
    case 'dismiss':
      return { ...s, toasts: s.toasts.filter((t) => t.id !== a.id) }
    case 'debug':
      return { ...s, debug: a.value }
    case 'startupError':
      return { ...s, startupError: a.message }
    case 'theme':
      return s.state ? { ...s, state: { ...s.state, theme: a.theme } } : s
    case 'event': {
      const p = a.payload as never
      switch (a.name) {
        case 'connections':
          return s.state ? { ...s, state: { ...s.state, connections: p } } : s
        case 'busy': {
          const busy = (p as AgentEvents['busy']).busy
          return s.state ? { ...s, state: { ...s.state, busy } } : s
        }
        case 'status':
          return { ...s, status: p }
        case 'log': {
          const log = [...s.log, (p as AgentEvents['log']).line]
          const drop = Math.max(0, log.length - LOG_LIMIT)
          return { ...s, log: drop ? log.slice(drop) : log, logStart: s.logStart + drop }
        }
        case 'toast': {
          const t = p as AgentEvents['toast']
          return reducer(s, { type: 'toast', tone: t.tone, text: t.text })
        }
        case 'registration': {
          const r = p as AgentEvents['registration']
          const state = s.state ? { ...s.state, registered: r.registered, storage_access: r.registered || s.state.storage_access } : s.state
          return { ...s, state, registration: { ok: r.ok, message: r.message } }
        }
      }
      return s
    }
  }
}

export function useAgent() {
  const [store, dispatch] = useReducer(reducer, initialStore)

  const refresh = useCallback(async () => {
    const state = await agent.getState()
    applyTheme(state.theme)
    dispatch({ type: 'state', state })
    return state
  }, [])

  useEffect(() => {
    const off = onAgentEvent((name, payload) => dispatch({ type: 'event', name, payload }))
    let cancelled = false
    const load = async () => {
      if (cancelled) return
      const state = await refresh()
      void agent.checkOdbc(state.config.fmp_dsn)
    }
    agentReady({ onLate: () => void load() })
      .then(load)
      .catch((e: unknown) => {
        if (!cancelled) dispatch({ type: 'startupError', message: e instanceof Error ? e.message : String(e) })
      })
    return () => {
      cancelled = true
      off()
    }
  }, [refresh])

  return {
    ...store,
    refresh,
    toast: (tone: 'ok' | 'error', text: string) => dispatch({ type: 'toast', tone, text }),
    dismissToast: (id: number) => dispatch({ type: 'dismiss', id }),
    setDebug: (value: boolean) => dispatch({ type: 'debug', value }),
    setTheme: (theme: Theme) => dispatch({ type: 'theme', theme }),
  }
}

export type AgentStore = ReturnType<typeof useAgent>
