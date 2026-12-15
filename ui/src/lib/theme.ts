import type { Theme } from './types'

/** Same mechanism as picaloco_web's useTheme: an explicit theme sets data-theme on <html>;
 *  'system' removes it so prefers-color-scheme decides. */
export function applyTheme(theme: Theme): void {
  const root = document.documentElement
  if (theme === 'system') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', theme)
}
