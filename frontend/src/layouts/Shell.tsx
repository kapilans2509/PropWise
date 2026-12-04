import { BarChart3, Building2, CalendarClock, FileText, Inbox, LayoutDashboard, LogOut, Menu, MessageSquare, Settings, Users, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../hooks/useAuth'
import type { Integrations } from '../services/api'

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/approvals', label: 'Approvals', icon: Inbox },
  { to: '/conversations', label: 'Conversations', icon: MessageSquare },
  { to: '/leads', label: 'Leads', icon: Users },
  { to: '/properties', label: 'Inventory', icon: Building2 },
  { to: '/follow-ups', label: 'Follow-ups and visits', icon: CalendarClock },
  { to: '/documents', label: 'Documents', icon: FileText },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function Shell() {
  const { user, signOut } = useAuth()
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  const status = useApi<Integrations>('/whatsapp/status')
  const pending = useApi<{ id: number }[]>('/approvals')
  useEffect(() => { setOpen(false); pending.reload() }, [loc.pathname]) // eslint-disable-line react-hooks/exhaustive-deps

  const nav = (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end}
          className={({ isActive }) => `flex items-center gap-3 rounded-[6px] px-3 min-h-9 text-sm transition-colors ${isActive ? 'bg-paper-3 text-ink font-medium' : 'text-ink-2 hover:bg-paper-2'}`}>
          <Icon size={16} strokeWidth={1.75} aria-hidden />
          <span className="flex-1">{label}</span>
          {to === '/approvals' && !!pending.data?.length && <span className="fig text-xs">{pending.data.length}</span>}
        </NavLink>
      ))}
    </nav>
  )

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[232px_1fr]">
      <aside className="hidden lg:flex flex-col gap-6 bg-paper-2 border-r border-rule px-3 py-5 sticky top-0 h-dvh">
        <Brand />
        {nav}
        <Account name={user?.name} role={user?.role} onOut={signOut} />
      </aside>

      <div className="lg:hidden sticky top-0 z-[200] flex items-center justify-between border-b border-rule bg-paper-2 px-4 h-14">
        <Brand />
        <button type="button" className="btn btn--quiet" aria-expanded={open} aria-controls="mobile-nav" onClick={() => setOpen(!open)}>
          {open ? <X size={18} aria-hidden /> : <Menu size={18} aria-hidden />}<span className="visually-hidden">Menu</span>
        </button>
      </div>
      {open && (
        <div id="mobile-nav" className="lg:hidden border-b border-rule bg-paper-2 px-3 pb-4">
          {nav}
          <Account name={user?.name} role={user?.role} onOut={signOut} />
        </div>
      )}

      <main className="min-w-0">
        {status.data?.mode === 'simulation' && (
          <p className="border-b border-rule bg-paper-2 px-6 py-2 text-xs text-ink-2">
            <strong className="font-medium">Simulation mode.</strong> WhatsApp is not connected, so approved replies are recorded here and never reach a customer.
            {status.data.llm_provider === 'rules' && ' AI runs on deterministic rules (no API key set).'}
          </p>
        )}
        <div className="mx-auto max-w-[1280px] px-4 sm:px-6 lg:px-10 py-8">
          <Outlet />
        </div>
      </main>
    </div>
  )
}

function Brand() {
  return (
    <NavLink to="/" aria-label="PropWise home" className="flex items-center gap-2 px-3 no-underline">
      <img src="/favicon.svg" width="24" height="24" alt="" />
      <span className="font-semibold tracking-[-0.02em] text-lg">PropWise</span>
    </NavLink>
  )
}

function Account({ name, role, onOut }: { name?: string; role?: string; onOut: () => void }) {
  return (
    <div className="mt-auto flex items-center justify-between gap-2 border-t border-rule pt-4 px-3">
      <div className="min-w-0">
        <p className="text-sm font-medium truncate">{name}</p>
        <p className="text-xs text-muted">{role}</p>
      </div>
      <button type="button" className="btn btn--quiet" onClick={onOut}><LogOut size={16} strokeWidth={1.75} aria-hidden /><span className="visually-hidden">Sign out</span></button>
    </div>
  )
}
