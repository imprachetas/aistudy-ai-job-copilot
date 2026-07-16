import { useState, useEffect } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Sidebar } from './Sidebar'
import { BottomNav } from './BottomNav'
import { Toaster } from 'react-hot-toast'
import { Menu } from 'lucide-react'
import { Bot } from 'lucide-react'

export function AppLayout() {
  const [collapsed, setCollapsed]   = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()

  useEffect(() => { setMobileOpen(false) }, [location.pathname])

  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') setMobileOpen(false) }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])

  return (
    <div className="flex h-screen overflow-hidden bg-slate-950">

      {/* Mobile overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Desktop sidebar — always visible */}
      <div className="hidden lg:flex flex-shrink-0">
        <Sidebar collapsed={collapsed} onToggle={() => setCollapsed(c => !c)} />
      </div>

      {/* Mobile sidebar — slide-in drawer */}
      <div className={`
        fixed inset-y-0 left-0 z-50 flex flex-shrink-0 transition-transform duration-300 lg:hidden shadow-2xl
        ${mobileOpen ? 'translate-x-0' : '-translate-x-full'}
      `}>
        <Sidebar collapsed={false} onToggle={() => setMobileOpen(false)} />
      </div>

      {/* Main content */}
      <div className="flex flex-col flex-1 min-w-0 overflow-hidden">

        {/* Mobile top bar */}
        <div
          className="flex items-center gap-3 px-4 py-3 border-b border-slate-800 lg:hidden flex-shrink-0"
          style={{ background: '#070f1e' }}
        >
          <button
            onClick={() => setMobileOpen(true)}
            className="p-2 -ml-1 rounded-lg text-slate-400 hover:text-teal-400 hover:bg-slate-800 transition-colors"
            aria-label="Open menu"
          >
            <Menu className="w-5 h-5" />
          </button>

          <div className="flex items-center gap-2 flex-1">
            <div className="w-6 h-6 rounded-md bg-teal-500/20 border border-teal-500/30 flex items-center justify-center">
              <Bot className="w-3.5 h-3.5 text-teal-400" />
            </div>
            <span style={{ fontFamily: '"DM Serif Display",serif' }} className="text-sm font-semibold text-slate-100">
              Job Copilot
            </span>
          </div>

          {/* Current page label */}
          <span className="mono text-[10px] text-slate-500 capitalize">
            {location.pathname === '/' ? 'home' : location.pathname.replace('/', '')}
          </span>
        </div>

        {/* Page content — add bottom padding on mobile for bottom nav */}
        <main className="flex-1 overflow-y-auto pb-16 lg:pb-0">
          <Outlet />
        </main>
      </div>

      {/* Mobile bottom nav */}
      <BottomNav />

      <Toaster
        position="bottom-center"
        toastOptions={{
          style: {
            background: '#1e293b',
            color: '#cbd5e1',
            border: '1px solid #334155',
            fontSize: '13px',
            maxWidth: '90vw',
            marginBottom: '72px', // above bottom nav
          },
          success: { iconTheme: { primary: '#2dd4bf', secondary: '#0f172a' } },
          error:   { iconTheme: { primary: '#fb7185', secondary: '#0f172a' } },
        }}
      />
    </div>
  )
}
