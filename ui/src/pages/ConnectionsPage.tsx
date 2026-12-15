import { CircleCheck, CircleHelp, CircleX, Info, Loader2, RefreshCw, Wrench } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { ConnectionDetails } from '../components/ConnectionDetails'
import { Button, Card, Muted, PageHeader } from '../components/ui'
import { agent } from '../lib/agent'
import type { AgentStore } from '../lib/store'
import type { ConnState, FmConfig } from '../lib/types'

const HINTS = {
  fmp_database: 'This is the name of the FileMaker Database you want to import.',
  fmp_user: 'The name of a FileMaker Pro user who has admin access. You may need to create one.',
  fmp_pwd: "The user's FileMaker Pro password, if assigned.",
  fmp_dsn: 'This is the name of the ODBC connector.',
}

function Field({ id, label, value, onChange, type = 'text' }: {
  id: keyof FmConfig; label: string; value: string; onChange: (v: string) => void; type?: string
}) {
  return (
    <label htmlFor={id} className="grid gap-1">
      <span className="flex items-center gap-1 text-xs font-medium text-muted">
        {label}
        <span title={HINTS[id]} className="cursor-help text-accent"><Info size={12} aria-hidden /></span>
      </span>
      <input id={id} aria-label={label} type={type} value={value} title={HINTS[id]} onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-border bg-background px-2.5 py-1.5 text-[13px] text-foreground focus:outline-2 focus:outline-accent" />
    </label>
  )
}

function StateIcon({ state }: { state: ConnState }) {
  if (state.ok === null && state.detail.startsWith('Testing')) return <Loader2 size={18} className="animate-spin text-muted" />
  if (state.ok === true) return <CircleCheck size={18} className="text-success" />
  if (state.ok === false) return <CircleX size={18} className="text-danger" />
  return <CircleHelp size={18} className="text-muted" />
}

function Node({ label, state, hint, onClick }: { label: string; state: ConnState; hint?: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} title={hint ?? state.detail}
      className="flex min-w-[110px] flex-col items-center gap-1.5 rounded-xl border border-border bg-background px-3 py-2.5 text-[13px] font-semibold hover:bg-nav-active">
      {label}
      <StateIcon state={state} />
    </button>
  )
}

const Link = () => <div aria-hidden className="h-px min-w-6 flex-1 bg-border" />

function Overall({ children, onClick, tone }: { children: ReactNode; onClick?: () => void; tone: string }) {
  return onClick ? (
    <button type="button" onClick={onClick} className={`text-[13px] font-medium underline-offset-2 hover:underline ${tone}`}>{children}</button>
  ) : (
    <p className={`text-[13px] font-medium ${tone}`}>{children}</p>
  )
}

export function ConnectionsPage({ store }: { store: AgentStore }) {
  const s = store.state!
  const [form, setForm] = useState<FmConfig>(s.config)
  const [showDetails, setShowDetails] = useState(false)
  const set = (k: keyof FmConfig) => (v: string) => setForm((f) => ({ ...f, [k]: v }))
  const c = s.connections
  const states = [c.filemaker.ok, c.odbc.ok, c.supabase.ok]

  const save = async () => {
    const r = await agent.saveConfig(form.fmp_database, form.fmp_user, form.fmp_pwd, form.fmp_dsn)
    store.toast(r.ok ? 'ok' : 'error', r.message ?? 'Saved')
    await store.refresh()
  }
  const setupOdbc = async () => {
    const r = await agent.setupOdbc(form.fmp_database, form.fmp_user, form.fmp_pwd, form.fmp_dsn)
    store.toast(r.ok ? 'ok' : 'error', r.message ?? '')
    if (r.ok) await store.refresh()
  }
  const db = form.fmp_database.trim() || 'your database'

  return (
    <div>
      <PageHeader title="Connections">
        <Button onClick={() => void agent.refreshAll(form.fmp_dsn, form.fmp_user, form.fmp_pwd)}>
          <RefreshCw size={14} /> Refresh All
        </Button>
      </PageHeader>

      <Card className="mb-4">
        <h2 className="mb-3 text-sm font-semibold">FileMaker Pro details</h2>
        <div className="grid grid-cols-2 gap-3">
          <Field id="fmp_database" label="Database Name" value={form.fmp_database} onChange={set('fmp_database')} />
          <Field id="fmp_user" label="User" value={form.fmp_user} onChange={set('fmp_user')} />
          <Field id="fmp_pwd" label="Password" type="password" value={form.fmp_pwd} onChange={set('fmp_pwd')} />
          <Field id="fmp_dsn" label="DSN" value={form.fmp_dsn} onChange={set('fmp_dsn')} />
        </div>
        <div className="mt-3 flex gap-2">
          <Button variant="primary" onClick={() => void save()}>Save</Button>
          <Button onClick={() => void setupOdbc()}>
            <Wrench size={14} /> Create / Update ODBC DSN
          </Button>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-sm font-semibold">Test connections</h2>
        <div className="flex items-center gap-2">
          <Node label="FileMaker Pro" state={c.filemaker}
            hint={`Make sure FileMaker Pro has "${db}" open before testing.`}
            onClick={() => void agent.testFilemaker(form.fmp_dsn, form.fmp_user, form.fmp_pwd)} />
          <Link />
          <Node label="ODBC" state={c.odbc} onClick={() => void agent.checkOdbc(form.fmp_dsn)} />
          <Link />
          <Node label="Supabase" state={c.supabase} onClick={() => void agent.testSupabase()} />
        </div>
        <div className="mt-3">
          {states.every((x) => x === true) ? (
            <Overall tone="text-success">✓ All OK!</Overall>
          ) : states.some((x) => x === false) ? (
            <Overall tone="text-warning" onClick={() => setShowDetails(true)}>
              ⚠ There were some problems -- click here for more info
            </Overall>
          ) : (
            <Overall tone="text-muted" onClick={() => setShowDetails(true)}>Not all connections tested yet.</Overall>
          )}
        </div>
        <Muted className="mt-1">Click a box to test just that connection.</Muted>
      </Card>

      {showDetails && <ConnectionDetails connections={c} onClose={() => setShowDetails(false)} />}
    </div>
  )
}
