// Small building blocks styled like picaloco_web's shadcn components (rounded, accent primary,
// bordered secondary), using the site's colour tokens from index.css.
import type { ButtonHTMLAttributes, ReactNode } from 'react'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost'
  size?: 'md' | 'lg'
  /** Shown as a hover tooltip; kept on a wrapper so it still shows while disabled. */
  hint?: string | null
}

export function Button({ variant = 'secondary', size = 'md', hint, className = '', children, ...rest }: ButtonProps) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent'
  const sizes = { md: 'px-3.5 py-2 text-[13px]', lg: 'px-5 py-2.5 text-[15px]' }
  const variants = {
    primary: 'bg-accent text-accent-foreground hover:brightness-110',
    secondary: 'border border-border bg-surface text-foreground hover:bg-nav-active',
    ghost: 'text-accent hover:bg-nav-active',
  }
  const button = (
    <button type="button" className={`${base} ${sizes[size]} ${variants[variant]} ${className}`} {...rest}>
      {children}
    </button>
  )
  return hint ? (
    <span title={hint} className="inline-flex">
      {button}
    </span>
  ) : (
    button
  )
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-[var(--radius)] border border-border bg-surface p-4 ${className}`}>{children}</section>
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="mb-4 flex items-center gap-3">
      <h1 className="page-title text-xl font-bold">{title}</h1>
      <div className="ml-auto flex items-center gap-2">{children}</div>
    </header>
  )
}

export function Muted({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <p className={`text-[12.5px] text-muted ${className}`}>{children}</p>
}
