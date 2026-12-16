import { render, screen, fireEvent } from '@testing-library/react'
import { vi, afterEach } from 'vitest'
import { SyncPage } from './SyncPage'
import { agent } from '../lib/agent'
import { fakeStore } from '../test-utils'

afterEach(() => vi.restoreAllMocks())

test('Sync now runs a real sync when connected and registered', () => {
  const run = vi.spyOn(agent, 'runAction').mockResolvedValue({ started: true })
  render(<SyncPage store={fakeStore()} onShowDetails={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: /Sync now/ }))
  expect(run).toHaveBeenCalledWith('sync', false)
  fireEvent.click(screen.getByRole('button', { name: /Check Sync/ }))
  expect(run).toHaveBeenCalledWith('check', false)
})

test('unregistered: Sync now disabled with reason, Check Sync still enabled', () => {
  render(<SyncPage store={fakeStore({}, { registered: false })} onShowDetails={() => {}} />)
  expect(screen.getByRole('button', { name: /Sync now/ })).toBeDisabled()
  expect(screen.getByRole('button', { name: /Check Sync/ })).toBeEnabled()
  expect(screen.getByText('Registration key required -- set one on the Registration page.')).toBeInTheDocument()
})

test('busy disables both buttons and shows the running status', () => {
  render(
    <SyncPage
      store={fakeStore({ status: { tone: 'running', text: '⏳ Running Sync...' } }, { busy: true })}
      onShowDetails={() => {}}
    />,
  )
  expect(screen.getByRole('button', { name: /Sync now/ })).toBeDisabled()
  expect(screen.getByRole('button', { name: /Check Sync/ })).toBeDisabled()
  expect(screen.getByText('⏳ Running Sync...')).toBeInTheDocument()
  expect(screen.getByRole('progressbar')).toBeInTheDocument()
})

test('log lines render in order', () => {
  render(<SyncPage store={fakeStore({ log: ['first', 'second'] })} onShowDetails={() => {}} />)
  const log = screen.getByRole('log')
  expect(log.textContent).toMatch(/first[\s\S]*second/)
})

test('a refused start shows its reason as an error toast', async () => {
  vi.spyOn(agent, 'runAction').mockResolvedValue({ started: false, reason: 'Already running.' })
  const store = fakeStore()
  render(<SyncPage store={store} onShowDetails={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: /Sync now/ }))
  await vi.waitFor(() => expect(store.toast).toHaveBeenCalledWith('error', 'Already running.'))
})

test('problems pill opens connection details', () => {
  const onShow = vi.fn()
  const store = fakeStore({}, { connections: { filemaker: { ok: false, detail: 'x' }, odbc: { ok: true, detail: '' }, supabase: { ok: true, detail: '' } } })
  render(<SyncPage store={store} onShowDetails={onShow} />)
  fireEvent.click(screen.getByRole('button', { name: /Problems/ }))
  expect(onShow).toHaveBeenCalled()
})
