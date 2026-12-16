import { FolderOpen, ImageUp, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { LogPanel } from '../components/LogPanel'
import { Button, Card, Muted, PageHeader } from '../components/ui'
import { agent } from '../lib/agent'
import { syncDisabledReason } from '../lib/gating'
import type { AgentStore } from '../lib/store'
import { startAction } from './SyncPage'

const UPLOAD_HINT =
  "Checks what's actually missing from storage (a quick database check, not a full FileMaker scan), " +
  'then pulls and uploads only those photos. Run Sync first so the catalog itself is up to date.\n\n' +
  'Usually fast -- only slow the first time, or after a large backlog builds up.'

const UPLOAD_CONFIRM =
  "Checks what's actually missing from storage first (a quick database check), then pulls and " +
  "uploads only those. Usually fast -- only slow if there's a real backlog (e.g. the very first " +
  'run, or after clearing the local cache).'

const clearConfirm = (count: number, mb: number) =>
  `This deletes ${count} locally-cached image file(s) (${mb} MB) from this computer only -- oci's ` +
  'Storage is unaffected, nothing already uploaded is lost.\n\n' +
  'The next Sync or Upload Images will simply re-pull whatever it needs from FileMaker Pro again ' +
  "(a routine Sync's own delta is small; a full Upload Images backfill re-walks the whole archive " +
  'over ODBC, same as any other cold-cache run).'

type Confirm = { title: string; body: string; label: string; run: () => void }

export function ImagesPage({ store }: { store: AgentStore }) {
  const s = store.state!
  const [confirm, setConfirm] = useState<Confirm | null>(null)
  const uploadReason =
    syncDisabledReason(s) ??
    (s.storage_access ? null : 'No registration key set and this build has no Storage access baked in.')

  const askUpload = () =>
    setConfirm({ title: 'Upload Images', body: UPLOAD_CONFIRM, label: 'Start now', run: () => void startAction(store, 'upload') })

  const askClear = async () => {
    const { count, mb } = await agent.imageCacheStats()
    if (count === 0) return store.toast('ok', 'Nothing cached locally right now.')
    setConfirm({
      title: 'Clear Local Image Cache',
      body: clearConfirm(count, mb),
      label: 'Clear it now',
      run: () => void agent.clearImageCache(),
    })
  }

  const openFolder = async () => {
    const r = await agent.openExportFolder()
    if (!r.ok && r.message) store.toast('error', r.message)
  }

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Images" />
      <div className="mb-4 grid gap-3 md:grid-cols-[1.4fr_1fr]">
        <Card>
          <h2 className="mb-1 text-sm font-semibold">Upload missing images</h2>
          <Muted>Sync already uploads each record's photo. Use this to catch up anything missed, or after a restore.</Muted>
          <div className="mt-3">
            <Button variant="primary" hint={uploadReason ?? UPLOAD_HINT} disabled={s.busy || !!uploadReason} onClick={askUpload}>
              <ImageUp size={16} /> Upload Images
            </Button>
          </div>
          {uploadReason && <Muted className="mt-2">{uploadReason}</Muted>}
        </Card>
        <Card>
          <h2 className="mb-1 text-sm font-semibold">On this computer</h2>
          <Muted>The local image cache and any rejects reports live in the export folder.</Muted>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button onClick={() => void openFolder()}>
              <FolderOpen size={16} /> Open Export Folder
            </Button>
            <Button disabled={s.busy} onClick={() => void askClear()}>
              <Trash2 size={16} /> Clear Local Image Cache
            </Button>
          </div>
        </Card>
      </div>
      <LogPanel store={store} />
      {confirm && (
        <ConfirmDialog
          title={confirm.title}
          body={confirm.body}
          confirmLabel={confirm.label}
          onCancel={() => setConfirm(null)}
          onConfirm={() => {
            confirm.run()
            setConfirm(null)
          }}
        />
      )}
    </div>
  )
}
