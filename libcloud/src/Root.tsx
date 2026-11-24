import { lazy, Suspense } from 'react'
import App from './App.tsx'

const OpsApp = lazy(() => import('./ops/OpsApp.tsx'))

export function Root() {
  const path = window.location.pathname
  const isOps = path === '/ops' || path.startsWith('/ops/')

  if (isOps) {
    return (
      <Suspense
        fallback={
          <div className="min-h-screen bg-[#0b0f19] flex items-center justify-center text-slate-400 font-mono text-sm">
            Loading Ops Dashboard...
          </div>
        }
      >
        <OpsApp />
      </Suspense>
    )
  }

  return <App />
}
