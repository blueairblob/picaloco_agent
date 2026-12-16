import { render, screen, fireEvent } from '@testing-library/react'
import { vi, afterEach } from 'vitest'
import { RegistrationPage } from './RegistrationPage'
import { agent } from '../lib/agent'
import { fakeStore } from '../test-utils'

afterEach(() => vi.restoreAllMocks())

test('saving a key shows Checking, then the result from the event', async () => {
  vi.spyOn(agent, 'registrationSaved').mockResolvedValue(false)
  vi.spyOn(agent, 'saveRegistrationKey').mockResolvedValue({ status: 'checking', message: 'Checking key...' })
  const { rerender } = render(<RegistrationPage store={fakeStore()} />)
  fireEvent.change(screen.getByLabelText('Registration Key'), { target: { value: 'bad' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save Key' }))
  expect(await screen.findByText('Checking key...')).toBeInTheDocument()
  rerender(<RegistrationPage store={fakeStore({ registration: { ok: false, message: '⚠ Registration key rejected: unknown key' } })} />)
  expect(await screen.findByText('⚠ Registration key rejected: unknown key')).toBeInTheDocument()
})

test('Save Key is disabled while the box is empty, so it can never wipe a saved key', async () => {
  vi.spyOn(agent, 'registrationSaved').mockResolvedValue(true)
  const save = vi.spyOn(agent, 'saveRegistrationKey')
  render(<RegistrationPage store={fakeStore()} />)
  expect(screen.getByRole('button', { name: 'Save Key' })).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Registration Key'), { target: { value: '   ' } })
  expect(screen.getByRole('button', { name: 'Save Key' })).toBeDisabled()
  expect(save).not.toHaveBeenCalled()
})

test('clearing a saved key is a separate, confirmed action', async () => {
  vi.spyOn(agent, 'registrationSaved').mockResolvedValue(true)
  const save = vi.spyOn(agent, 'saveRegistrationKey').mockResolvedValue({ status: 'cleared', message: 'Key cleared.' })
  const store = fakeStore()
  render(<RegistrationPage store={store} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Clear saved key' }))
  expect(save).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Clear key' }))
  expect(await screen.findByText('Key cleared.')).toBeInTheDocument()
  expect(save).toHaveBeenCalledWith('')
  expect(store.refresh).toHaveBeenCalled()
})

test('says when a key is already saved', async () => {
  vi.spyOn(agent, 'registrationSaved').mockResolvedValue(true)
  render(<RegistrationPage store={fakeStore()} />)
  expect(await screen.findByText('A key is already saved for this install.')).toBeInTheDocument()
})
