import { useEffect, useState } from 'react'
import { ConnectionDetails } from './components/ConnectionDetails'
import { Sidebar } from './components/Sidebar'
import { Toasts } from './components/Toasts'
import { startPage, type Page } from './lib/gating'
import { useAgent } from './lib/store'
import { AboutPage } from './pages/AboutPage'
import { ConnectionsPage } from './pages/ConnectionsPage'
import { ImagesPage } from './pages/ImagesPage'
import { RegistrationPage } from './pages/RegistrationPage'
import { SyncPage } from './pages/SyncPage'

export default function App() {
  const store = useAgent()
  const [page, setPage] = useState<Page | null>(null)
  const [showDetails, setShowDetails] = useState(false)

  // Pick the start page once, when the first state arrives.
  useEffect(() => {
    if (store.state && page === null) setPage(startPage(store.state))
  }, [store.state, page])

  if (store.startupError) {
    return (
      <div role="alert" className="grid h-full place-items-center p-8 text-center">
        <div className="max-w-sm">
          <p className="page-title mb-2 text-lg font-bold">Picaloco Agent couldn't start</p>
          <p className="text-[13px] text-muted">{store.startupError}</p>
        </div>
      </div>
    )
  }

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
        {page === 'sync' && <SyncPage store={store} onShowDetails={() => setShowDetails(true)} />}
        {page === 'images' && <ImagesPage store={store} />}
        {page === 'connections' && <ConnectionsPage store={store} />}
        {page === 'registration' && <RegistrationPage store={store} />}
        {page === 'about' && <AboutPage version={s.version} />}
      </main>
      {showDetails && <ConnectionDetails connections={s.connections} onClose={() => setShowDetails(false)} />}
      <Toasts toasts={store.toasts} onDismiss={store.dismissToast} />
    </div>
  )
}
