import { KeyRound } from 'lucide-react'
import { ConfirmDialog } from '../components/ConfirmDialog'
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
  const [saved, setSaved] = useState(false)
  const [confirmClear, setConfirmClear] = useState(false)
  const lastResult = useRef(store.registration)

  useEffect(() => {
    void agent.registrationSaved().then((isSaved) => {
      setSaved(isSaved)
      if (isSaved) setMsg((m) => m ?? { tone: 'muted', text: 'A key is already saved for this install.' })
    })
  }, [])

  // The real check happens in Python, off the UI thread; its result arrives as a 'registration' event.
  useEffect(() => {
    if (store.registration && store.registration !== lastResult.current) {
      lastResult.current = store.registration
      setMsg({ tone: store.registration.ok ? 'ok' : 'error', text: store.registration.message })
    }
  }, [store.registration])

  // Save Key needs a non-empty key: an empty save would silently delete the saved one.
  // Clearing is its own, confirmed action below.
  const submit = async (value: string) => {
    const r = await agent.saveRegistrationKey(value)
    setMsg({ tone: 'muted', text: r.message })
    setSaved(r.status !== 'cleared')
    if (r.status === 'cleared') setKey('')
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
          <Button variant="primary" disabled={!key.trim()} onClick={() => void submit(key)}>
            <KeyRound size={14} /> Save Key
          </Button>
        </div>
        {msg && <p className={`mt-2 text-[13px] font-medium ${tone}`}>{msg.text}</p>}
        <Muted className="mt-3">{HINT}</Muted>
        {saved && (
          <button type="button" onClick={() => setConfirmClear(true)}
            className="mt-3 text-xs font-medium text-danger underline-offset-2 hover:underline">
            Clear saved key
          </button>
        )}
      </Card>
      {confirmClear && (
        <ConfirmDialog
          title="Clear registration key"
          body={'This removes the registration key from this computer. Sync and Upload Images stop working until a key is entered again.'}
          confirmLabel="Clear key"
          onCancel={() => setConfirmClear(false)}
          onConfirm={() => {
            setConfirmClear(false)
            void submit('')
          }}
        />
      )}
    </div>
  )
}
