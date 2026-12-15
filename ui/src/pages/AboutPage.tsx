import { Card, Muted, PageHeader } from '../components/ui'

export function AboutPage({ version }: { version: string }) {
  return (
    <div>
      <PageHeader title="About" />
      <Card className="max-w-xl">
        <div className="mb-2 flex items-center gap-3">
          <div className="grid h-10 w-10 place-items-center rounded-xl bg-accent text-lg font-bold text-accent-foreground">P</div>
          <div>
            <p className="app-title text-base font-bold">Picaloco Agent</p>
            <Muted>Version {version}</Muted>
          </div>
        </div>
        <p className="text-[13px]">A minimal sync tool for the RAT FileMaker Pro desktop.</p>
        <Muted>Configure, test, check, and sync -- nothing else.</Muted>
      </Card>
    </div>
  )
}
