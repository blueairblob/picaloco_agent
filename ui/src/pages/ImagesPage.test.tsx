import { render, screen, fireEvent } from '@testing-library/react'
import { vi, afterEach } from 'vitest'
import { ImagesPage } from './ImagesPage'
import { agent } from '../lib/agent'
import { fakeStore } from '../test-utils'

afterEach(() => vi.restoreAllMocks())

test('Upload Images asks first and only runs after confirming', async () => {
  const run = vi.spyOn(agent, 'runAction').mockResolvedValue({ started: true })
  render(<ImagesPage store={fakeStore()} />)
  fireEvent.click(screen.getByRole('button', { name: /Upload Images/ }))
  expect(screen.getByRole('dialog')).toHaveTextContent('Checks what\'s actually missing from storage first')
  expect(run).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Start now' }))
  await vi.waitFor(() => expect(run).toHaveBeenCalledWith('upload', false))
})

test('Upload Images is gated like Sync', () => {
  render(<ImagesPage store={fakeStore({}, { registered: false })} />)
  expect(screen.getByRole('button', { name: /Upload Images/ })).toBeDisabled()
})

test('Clear cache with nothing cached just says so', async () => {
  vi.spyOn(agent, 'imageCacheStats').mockResolvedValue({ count: 0, mb: 0 })
  const clear = vi.spyOn(agent, 'clearImageCache').mockResolvedValue()
  const store = fakeStore()
  render(<ImagesPage store={store} />)
  fireEvent.click(screen.getByRole('button', { name: /Clear Local Image Cache/ }))
  await vi.waitFor(() => expect(store.toast).toHaveBeenCalledWith('ok', 'Nothing cached locally right now.'))
  expect(clear).not.toHaveBeenCalled()
})

test('Clear cache confirms with count and size, then clears', async () => {
  vi.spyOn(agent, 'imageCacheStats').mockResolvedValue({ count: 132, mb: 48 })
  const clear = vi.spyOn(agent, 'clearImageCache').mockResolvedValue()
  render(<ImagesPage store={fakeStore()} />)
  fireEvent.click(screen.getByRole('button', { name: /Clear Local Image Cache/ }))
  const dialog = await screen.findByRole('dialog')
  expect(dialog).toHaveTextContent('This deletes 132 locally-cached image file(s) (48 MB)')
  fireEvent.click(screen.getByRole('button', { name: 'Clear it now' }))
  await vi.waitFor(() => expect(clear).toHaveBeenCalled())
})
