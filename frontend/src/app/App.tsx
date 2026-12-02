import { BackendStatus } from '../features/health/BackendStatus'

export function App() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-4xl px-6 py-5 text-sm font-bold tracking-tight sm:px-10">
          NexusRAG <span className="font-medium text-slate-500">Enterprise</span>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-6 py-12 sm:px-10 sm:py-20">
        <BackendStatus />
      </main>
    </div>
  )
}
