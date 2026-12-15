import { render, screen, fireEvent } from '@testing-library/react'
import { vi, afterEach } from 'vitest'
import { ConnectionsPage } from './ConnectionsPage'
import { agent } from '../lib/agent'
import { fakeStore } from '../test-utils'

afterEach(() => vi.restoreAllMocks())

test('clicking the FileMaker node tests with the field values', () => {
  const t = vi.spyOn(agent, 'testFilemaker').mockResolvedValue()
  render(<ConnectionsPage store={fakeStore()} />)
  fireEvent.change(screen.getByLabelText('User'), { target: { value: 'admin' } })
  fireEvent.click(screen.getByRole('button', { name: /^FileMaker Pro/ }))
  expect(t).toHaveBeenCalledWith('rat', 'admin', 'pw')
})

test('a failed connection shows the problems line, which opens copyable details', () => {
  const store = fakeStore({}, {
    connections: {
      filemaker: { ok: true, detail: 'ok' },
      odbc: { ok: false, detail: 'No DSN named "rat" found' },
      supabase: { ok: null, detail: 'Not tested' },
    },
  })
  render(<ConnectionsPage store={store} />)
  fireEvent.click(screen.getByRole('button', { name: '⚠ There were some problems -- click here for more info' }))
  const dialog = screen.getByRole('dialog')
  expect(dialog).toHaveTextContent('✗ ODBC: No DSN named "rat" found')
  expect(dialog).toHaveTextContent('✓ FileMaker Pro: ok')
  expect(dialog).toHaveTextContent('? Supabase: Not tested')
  expect(screen.getByRole('button', { name: 'Copy to Clipboard' })).toBeInTheDocument()
})

test('all OK shows the all-OK line', () => {
  render(<ConnectionsPage store={fakeStore()} />)
  expect(screen.getByText('✓ All OK!')).toBeInTheDocument()
})

test('Create ODBC with no database name shows the bridge message', async () => {
  vi.spyOn(agent, 'setupOdbc').mockResolvedValue({ ok: false, message: 'Enter the FileMaker Database Name first.' })
  const store = fakeStore()
  render(<ConnectionsPage store={store} />)
  fireEvent.change(screen.getByLabelText('Database Name'), { target: { value: '' } })
  fireEvent.click(screen.getByRole('button', { name: /Create \/ Update ODBC DSN/ }))
  await vi.waitFor(() => expect(store.toast).toHaveBeenCalledWith('error', 'Enter the FileMaker Database Name first.'))
})

test('Save stores the details and refreshes state', async () => {
  const save = vi.spyOn(agent, 'saveConfig').mockResolvedValue({ ok: true, message: 'FileMaker connection details saved.' })
  const store = fakeStore()
  render(<ConnectionsPage store={store} />)
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(store.toast).toHaveBeenCalledWith('ok', 'FileMaker connection details saved.'))
  expect(save).toHaveBeenCalledWith('RATcatalogue', 'train', 'pw', 'rat')
  expect(store.refresh).toHaveBeenCalled()
})
