import { render, screen, fireEvent } from '@testing-library/react'
import { vi } from 'vitest'
import { Sidebar } from './Sidebar'
import { agent } from '../lib/agent'
import type { Connections } from '../lib/types'

const conns: Connections = {
  filemaker: { ok: true, detail: '' },
  odbc: { ok: false, detail: '' },
  supabase: { ok: true, detail: '' },
}

test('renders the five pages in order and switches theme', async () => {
  const spy = vi.spyOn(agent, 'setTheme').mockResolvedValue({ ok: true })
  const onNavigate = vi.fn()
  const onTheme = vi.fn()
  render(
    <Sidebar page="sync" onNavigate={onNavigate} connections={conns} busy={false}
      registered={false} theme="system" onThemeChange={onTheme} />,
  )
  const items = screen.getAllByRole('button', { name: /^(Sync|Images|Connections|Registration|About)/ })
  expect(items.map((b) => b.textContent?.trim())).toEqual(['Sync', 'Images', 'Connections', 'Registration', 'About'])
  expect(screen.getByRole('button', { name: /^Sync/ })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByLabelText('Connections: problems')).toBeInTheDocument()
  expect(screen.getByLabelText('Registration needed')).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: /^Images/ }))
  expect(onNavigate).toHaveBeenCalledWith('images')

  fireEvent.change(screen.getByLabelText('Theme'), { target: { value: 'dark' } })
  expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
  expect(spy).toHaveBeenCalledWith('dark')
  expect(onTheme).toHaveBeenCalledWith('dark')
})
