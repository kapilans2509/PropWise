import { AlertTriangle, RotateCw } from 'lucide-react'
import type { ReactNode } from 'react'

export const inr = (n: number | null | undefined, rent = false) => {
  if (n === null || n === undefined) return '-'
  if (rent) return `₹${n.toLocaleString('en-IN')}/mo`
  if (n >= 1e7) return `₹${+(n / 1e7).toFixed(2)} Cr`
  if (n >= 1e5) return `₹${+(n / 1e5).toFixed(1)} L`
  return `₹${n.toLocaleString('en-IN')}`
}
export const budget = (min: number | null, max: number | null, rent = false) =>
  min && max ? `${inr(min, rent)} to ${inr(max, rent)}` : max ? `up to ${inr(max, rent)}` : min ? `from ${inr(min, rent)}` : '-'
export const when = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '-'
export const day = (iso: string) => new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
export const human = (s: string | null | undefined) => (s ? s.replaceAll('_', ' ') : '-')

// The signature: every status is a dot and a word. hot = act now, ink = ready, wait = needs a nudge,
// good = done, bad = went wrong, off = closed, new = untouched.
export const STATUS_TONE: Record<string, string> = {
  high_intent: 'hot', qualified: 'ink', follow_up: 'wait', new: 'new', converted: 'good', not_suitable: 'off', lost: 'off',
  pending: 'wait', sending: 'wait', sent: 'good', delivered: 'good', read: 'good', accepted: 'ink', simulated: 'new',
  failed: 'bad', rejected: 'off', done: 'good', completed: 'good', scheduled: 'ink', cancelled: 'off', no_show: 'bad',
  available: 'good', on_hold: 'wait', sold: 'off', rented: 'off', received: 'new',
}
const STATUS_LABEL: Record<string, string> = { high_intent: 'High intent', follow_up: 'Follow-up', not_suitable: 'Not suitable', simulated: 'Simulated, not sent', no_show: 'No show', on_hold: 'On hold' }
export const statusLabel = (v: string) => STATUS_LABEL[v] ?? v.charAt(0).toUpperCase() + human(v).slice(1)

export function Tag({ value, children }: { value?: string; children?: ReactNode }) {
  return (
    <span className="status">
      <span className="dot" data-tone={STATUS_TONE[value ?? ''] ?? 'new'} aria-hidden />
      {children ?? (value ? statusLabel(value) : '')}
    </span>
  )
}
export const DemoTag = () => <span className="tag" title="Sample data, not a real customer or listing">Demo</span>

export function PageHead({ title, sub, actions }: { title: string; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4 mb-6">
      <div>
        <h1>{title}</h1>
        {sub && <p className="text-sm text-muted mt-1">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading" className="space-y-3 py-2">
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton h-9" style={{ width: `${92 - i * 9}%` }} />)}
    </div>
  )
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 py-6 text-sm">
      <AlertTriangle size={18} className="text-error" aria-hidden />
      <span>{message}</span>
      {retry && <button type="button" className="btn btn--quiet" onClick={retry}><RotateCw size={16} strokeWidth={1.75} aria-hidden /> Try again</button>}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="py-10 text-sm">
      <p className="font-medium text-ink">{title}</p>
      {children && <div className="text-muted mt-1 max-w-prose">{children}</div>}
    </div>
  )
}

/** Renders the four states of a data region. */
export function Region<T>({ q, empty, children, rows }: {
  q: { data: T | null; error: string | null; loading: boolean; reload: () => void }
  empty?: (d: T) => ReactNode | false; children: (d: T) => ReactNode; rows?: number
}) {
  if (q.loading && !q.data) return <Loading rows={rows} />
  if (q.error) return <ErrorState message={q.error} retry={q.reload} />
  if (!q.data) return null
  const e = empty?.(q.data)
  return <>{e || children(q.data)}</>
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="block text-xs text-muted mt-1">{hint}</span>}
    </label>
  )
}

export function Panel({ title, actions, children, className = '' }: { title?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`border-t border-rule-2 pt-4 ${className}`}>
      {(title || actions) && (
        <div className="flex items-center justify-between gap-3 mb-3">
          {title && <h2>{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  )
}

export function Notice({ tone = 'info', children }: { tone?: 'info' | 'error' | 'ok'; children: ReactNode }) {
  const cls = tone === 'error' ? 'border-error text-error' : tone === 'ok' ? 'border-success text-success' : 'border-rule-2 text-ink-2'
  return <p role={tone === 'error' ? 'alert' : 'status'} className={`text-sm border-l-2 pl-3 py-1 ${cls}`}>{children}</p>
}
