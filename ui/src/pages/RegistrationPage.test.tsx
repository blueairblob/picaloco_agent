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

test('saving an empty key clears it', async () => {
  vi.spyOn(agent, 'registrationSaved').mockResolvedValue(false)
  vi.spyOn(agent, 'saveRegistrationKey').mockResolvedValue({ status: 'cleared', message: 'Key cleared.' })
  const store = fakeStore()
  render(<RegistrationPage store={store} />)
  fireEvent.click(screen.getByRole('button', { name: 'Save Key' }))
  expect(await screen.findByText('Key cleared.')).toBeInTheDocument()
  expect(store.refresh).toHaveBeenCalled()
})

test('says when a key is already saved', async () => {
  vi.spyOn(agent, 'registrationSaved').mockResolvedValue(true)
  render(<RegistrationPage store={fakeStore()} />)
  expect(await screen.findByText('A key is already saved for this install.')).toBeInTheDocument()
})
