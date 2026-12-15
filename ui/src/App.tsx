import { useEffect, useState } from 'react'
import { Sidebar } from './components/Sidebar'
import { Toasts } from './components/Toasts'
import { startPage, type Page } from './lib/gating'
import { useAgent } from './lib/store'
import { ImagesPage } from './pages/ImagesPage'
import { SyncPage } from './pages/SyncPage'

export default function App() {
  const store = useAgent()
  const [page, setPage] = useState<Page | null>(null)

  // Pick the start page once, when the first state arrives.
  useEffect(() => {
    if (store.state && page === null) setPage(startPage(store.state))
  }, [store.state, page])

  if (!store.state || page === null) {
    return <div className="grid h-full place-items-center text-muted">Starting…</div>
  }

  const s = store.state
  return (
    <div className="flex h-full">
      <Sidebar
        page={page}
        onNavigate={setPage}
        connections={s.connections}
        busy={s.busy}
        registered={s.registered}
        theme={s.theme}
        onThemeChange={store.setTheme}
      />
      <main className="min-w-0 flex-1 overflow-auto p-5">
        {page === 'sync' && <SyncPage store={store} onShowDetails={() => setPage('connections')} />}
        {page === 'images' && <ImagesPage store={store} />}
        {page !== 'sync' && page !== 'images' && <h1 className="page-title text-xl font-bold capitalize">{page}</h1>}
      </main>
      <Toasts toasts={store.toasts} onDismiss={store.dismissToast} />
    </div>
  )
}
