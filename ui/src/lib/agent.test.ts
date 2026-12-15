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
    api: { run_action: async (...args: unknown[]) => { calls.push(args); return { started: true } } },
  } as never
  const r = await agent.runAction('sync', true)
  expect(r).toEqual({ started: true })
  expect(calls).toEqual([['sync', true]])
  delete window.pywebview
})
