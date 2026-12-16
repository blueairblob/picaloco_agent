import { RefreshCw, ScanSearch } from 'lucide-react'
import { LogPanel } from '../components/LogPanel'
import { StatusPill } from '../components/StatusPill'
import { Button, Card, Muted, PageHeader } from '../components/ui'
import { agent } from '../lib/agent'
import { checkDisabledReason, syncDisabledReason } from '../lib/gating'
import type { AgentStore } from '../lib/store'
import type { ActionKind } from '../lib/types'

export async function startAction(store: AgentStore, kind: ActionKind) {
  const r = await agent.runAction(kind, store.debug)
  if (!r.started && r.reason) store.toast('error', r.reason)
}

export function SyncPage({ store, onShowDetails }: { store: AgentStore; onShowDetails: () => void }) {
  const s = store.state!
  const checkReason = checkDisabledReason(s)
  const syncReason = syncDisabledReason(s)
  const reason = syncReason ?? checkReason

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Sync">
        <StatusPill connections={s.connections} onShowDetails={onShowDetails} />
      </PageHeader>
      <Card className="mb-4">
        <p className="text-[13px]">
          Copies new and changed records from FileMaker Pro to the picaloco database, with their photos.
          Use <b>Check Sync</b> first to see what would change without touching anything.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button hint={checkReason} disabled={s.busy || !!checkReason} onClick={() => void startAction(store, 'check')}>
            <ScanSearch size={16} /> Check Sync
          </Button>
          <Button variant="primary" size="lg" hint={syncReason} disabled={s.busy || !!syncReason}
            onClick={() => void startAction(store, 'sync')}>
            <RefreshCw size={16} className={s.busy ? 'animate-spin' : ''} /> Sync now
          </Button>
        </div>
        {reason && <Muted className="mt-2">{reason}</Muted>}
      </Card>
      <LogPanel store={store} />
    </div>
  )
}
