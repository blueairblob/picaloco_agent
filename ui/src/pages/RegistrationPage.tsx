import { KeyRound } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button, Card, Muted, PageHeader } from '../components/ui'
import { agent } from '../lib/agent'
import type { AgentStore } from '../lib/store'

const HINT =
  'The registration key you were given for this install -- unlocks the Supabase/oci connection ' +
  "needed for Sync and Upload Images. Ask whoever set this up if you don't have one."

type Msg = { tone: 'muted' | 'ok' | 'error'; text: string }

export function RegistrationPage({ store }: { store: AgentStore }) {
  const [key, setKey] = useState('')
  const [msg, setMsg] = useState<Msg | null>(null)
  const lastResult = useRef(store.registration)

  useEffect(() => {
    void agent.registrationSaved().then((saved) => {
      if (saved) setMsg((m) => m ?? { tone: 'muted', text: 'A key is already saved for this install.' })
    })
  }, [])

  // The real check happens in Python, off the UI thread; its result arrives as a 'registration' event.
  useEffect(() => {
    if (store.registration && store.registration !== lastResult.current) {
      lastResult.current = store.registration
      setMsg({ tone: store.registration.ok ? 'ok' : 'error', text: store.registration.message })
    }
  }, [store.registration])

  const save = async () => {
    const r = await agent.saveRegistrationKey(key)
    setMsg({ tone: 'muted', text: r.message })
    await store.refresh()
  }

  const tone = msg?.tone === 'ok' ? 'text-success' : msg?.tone === 'error' ? 'text-danger' : 'text-muted'

  return (
    <div>
      <PageHeader title="Registration" />
      <Card className="max-w-xl">
        <label htmlFor="reg-key" className="mb-1 block text-xs font-medium text-muted">Registration Key</label>
        <div className="flex gap-2">
          <input id="reg-key" aria-label="Registration Key" value={key} onChange={(e) => setKey(e.target.value)}
            autoComplete="off" spellCheck={false}
            className="min-w-0 flex-1 rounded-lg border border-border bg-background px-2.5 py-1.5 font-mono text-[13px] focus:outline-2 focus:outline-accent" />
          <Button variant="primary" onClick={() => void save()}>
            <KeyRound size={14} /> Save Key
          </Button>
        </div>
        {msg && <p className={`mt-2 text-[13px] font-medium ${tone}`}>{msg.text}</p>}
        <Muted className="mt-3">{HINT}</Muted>
      </Card>
    </div>
  )
}
