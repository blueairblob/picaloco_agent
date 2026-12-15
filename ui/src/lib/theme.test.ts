import { applyTheme } from './theme'

test('applyTheme sets data-theme for an explicit theme', () => {
  applyTheme('bespoke')
  expect(document.documentElement.getAttribute('data-theme')).toBe('bespoke')
})

test('applyTheme removes data-theme for system', () => {
  applyTheme('dark')
  applyTheme('system')
  expect(document.documentElement.hasAttribute('data-theme')).toBe(false)
})
