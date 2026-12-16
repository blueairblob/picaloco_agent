import { agent, onAgentEvent } from './agent'

test('falls back to the mock backend outside pywebview', async () => {
  const state = await agent.getState()
  expect(state.theme).toBe('system')
  expect(Object.keys(state.connections).sort()).toEqual(['filemaker', 'odbc', 'supabase'])
})

test('onAgentEvent receives events emitted by Python', () => {
  const seen: unknown[] = []
  const off = onAgentEvent((name, payload) => seen.push([name, payload]))
  window.__agent!.emit('log', { line: 'x' })
  off()
  window.__agent!.emit('log', { line: 'y' })
  expect(seen).toEqual([['log', { line: 'x' }]])
})

test('calls go to window.pywebview.api with snake_case names when present', async () => {
  const calls: unknown[] = []
  window.pywebview = {
    api: {
      get_state: async () => ({}),
      run_action: async (...args: unknown[]) => { calls.push(args); return { started: true } },
    },
  } as never
  const r = await agent.runAction('sync', true)
  expect(r).toEqual({ started: true })
  expect(calls).toEqual([['sync', true]])
  delete window.pywebview
})

import { vi, afterEach as afterEachHook } from 'vitest'
import { agentReady, bridgeReady } from './agent'

afterEachHook(() => {
  vi.unstubAllEnvs()
  delete window.pywebview
})

const realApi = () =>
  ({ api: { get_state: async () => ({ theme: 'dark' }) } }) as never

test('bridgeReady is false while pywebview.api is still being filled in', () => {
  window.pywebview = { api: {} } as never
  expect(bridgeReady()).toBe(false)
  window.pywebview = realApi()
  expect(bridgeReady()).toBe(true)
})

test('in production, calls never fall back to the mock', async () => {
  vi.stubEnv('PROD', true)
  await expect(agent.getState()).rejects.toThrow(/not ready/)
})

test('in production, agentReady fails instead of timing out to the mock', async () => {
  vi.stubEnv('PROD', true)
  await expect(agentReady({ timeoutMs: 30 })).rejects.toThrow(/did not start/)
})

test('in production, agentReady resolves once the real API is filled in', async () => {
  vi.stubEnv('PROD', true)
  const p = agentReady({ timeoutMs: 2000 })
  window.pywebview = realApi()
  window.dispatchEvent(new Event('pywebviewready'))
  await expect(p).resolves.toBeUndefined()
  await expect(agent.getState()).resolves.toEqual({ theme: 'dark' })
})

test('in dev, a late pywebviewready after the mock fallback triggers onLate', async () => {
  const onLate = vi.fn()
  await agentReady({ timeoutMs: 10, onLate })
  window.pywebview = realApi()
  window.dispatchEvent(new Event('pywebviewready'))
  expect(onLate).toHaveBeenCalledTimes(1)
})
