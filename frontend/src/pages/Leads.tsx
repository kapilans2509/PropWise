import { Plus, Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { DemoTag, Empty, Field, Notice, PageHead, Region, Tag, budget, human, when } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { api, qs, type Lead, type User } from '../services/api'

export const STATUSES = ['new', 'qualified', 'high_intent', 'follow_up', 'not_suitable', 'converted', 'lost'] as const
export const TYPES = ['apartment', 'villa', 'independent_house', 'plot', 'studio', 'penthouse', 'row_house', 'commercial'] as const

export default function Leads() {
  const [params, setParams] = useSearchParams()
  const f = Object.fromEntries(params) as Record<string, string>
  const q = useApi<Lead[]>(`/leads${qs(f)}`)
  const users = useApi<User[]>('/users')
  const [adding, setAdding] = useState(false)
  const set = (k: string, v: string) => { const p = new URLSearchParams(params); if (v) p.set(k, v); else p.delete(k); setParams(p, { replace: true }) }
  const userName = (id: number | null) => users.data?.find((u) => u.id === id)?.name ?? 'Unassigned'

  return (
    <>
      <PageHead title="Leads" sub={q.data ? `${q.data.length} shown` : undefined}
        actions={<button type="button" className="btn btn--ink" onClick={() => setAdding(!adding)}><Plus size={16} strokeWidth={1.75} aria-hidden /> New lead</button>} />
      {adding && <NewLead users={users.data ?? []} onDone={() => { setAdding(false); q.reload() }} />}

      <div className="grid gap-3 grid-cols-2 md:grid-cols-[minmax(0,2fr)_repeat(4,minmax(0,1fr))] mb-6 items-end">
        <label className="col-span-2 md:col-span-1 relative">
          <span className="label">Search</span>
          <Search size={16} strokeWidth={1.75} className="absolute left-3 bottom-[11px] text-muted" aria-hidden />
          <input className="input pl-9" type="search" placeholder="Name, phone or area" defaultValue={f.q} onChange={(e) => set('q', e.target.value)} />
        </label>
        <Field label="Status">
          <select className="input" value={f.status ?? ''} onChange={(e) => set('status', e.target.value)}>
            <option value="">All</option>{STATUSES.map((s) => <option key={s} value={s}>{human(s)}</option>)}
          </select>
        </Field>
        <Field label="Location"><input className="input" defaultValue={f.location} onChange={(e) => set('location', e.target.value)} /></Field>
        <Field label="Budget from (₹)"><input className="input" inputMode="numeric" defaultValue={f.budget_min} onChange={(e) => set('budget_min', e.target.value.replace(/\D/g, ''))} /></Field>
        <Field label="Budget up to (₹)"><input className="input" inputMode="numeric" defaultValue={f.budget_max} onChange={(e) => set('budget_max', e.target.value.replace(/\D/g, ''))} /></Field>
      </div>

      <Region q={q} rows={8} empty={(d) => !d.length && <Empty title={Object.keys(f).length ? 'No leads match these filters.' : 'No leads yet'}>Leads are created from WhatsApp messages or added by hand.</Empty>}>
        {(leads) => (
          <div className="overflow-x-auto">
            <table className="table min-w-[860px]">
              <thead><tr><th>Lead</th><th>Status</th><th>Looking for</th><th>Budget</th><th>Timeline</th><th>Broker</th><th>Updated</th></tr></thead>
              <tbody>
                {leads.map((l) => (
                  <tr key={l.id}>
                    <td className="sticky left-0 bg-paper">
                      <Link to={`/leads/${l.id}`} className="font-medium">{l.name ?? 'Unnamed'}</Link>{' '}{l.is_demo && <DemoTag />}
                      <span className="block fig text-xs text-muted">{l.phone}</span>
                    </td>
                    <td><Tag value={l.status} /></td>
                    <td>{[l.bedrooms && `${l.bedrooms} BHK`, l.property_type && human(l.property_type), l.location ?? l.city].filter(Boolean).join(', ') || '-'}
                      {l.intent && <span className="block text-xs text-muted">to {l.intent}</span>}</td>
                    <td className="money">{budget(l.budget_min, l.budget_max, l.intent === 'rent')}</td>
                    <td>{l.timeline ?? '-'}</td>
                    <td>{userName(l.assigned_to_id)}</td>
                    <td className="text-muted whitespace-nowrap">{when(l.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Region>
    </>
  )
}

export function leadPayload(form: HTMLFormElement) {
  const f = Object.fromEntries(new FormData(form)) as Record<string, string>
  const out: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(f)) {
    if (['bedrooms', 'budget_min', 'budget_max', 'assigned_to_id'].includes(k)) out[k] = v ? Number(v) : null
    else if (k === 'amenities') out[k] = v.split(',').map((s) => s.trim()).filter(Boolean)
    else out[k] = v || null
  }
  return out
}

function NewLead({ users, onDone }: { users: User[]; onDone: () => void }) {
  const nav = useNavigate()
  const [error, setError] = useState<string | null>(null)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    try {
      const lead = await api<Lead>('/leads', { body: { ...leadPayload(e.currentTarget), status: 'new', source: 'manual' } })
      onDone()
      nav(`/leads/${lead.id}`)
    } catch (err) { setError((err as Error).message) }
  }
  return (
    <form onSubmit={submit} className="border-t border-b border-rule-2 py-5 mb-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <Field label="Name"><input className="input" name="name" autoComplete="off" /></Field>
      <Field label="WhatsApp number"><input className="input fig" name="phone" inputMode="tel" placeholder="919800000000" /></Field>
      <Field label="Location"><input className="input" name="location" /></Field>
      <Field label="City"><input className="input" name="city" defaultValue="Bengaluru" /></Field>
      <Field label="Intent"><select className="input" name="intent"><option value="">Unknown</option><option value="buy">Buy</option><option value="rent">Rent</option></select></Field>
      <Field label="Bedrooms"><input className="input" name="bedrooms" type="number" min={0} max={10} /></Field>
      <Field label="Budget up to (₹)"><input className="input" name="budget_max" inputMode="numeric" /></Field>
      <Field label="Assign to">
        <select className="input" name="assigned_to_id"><option value="">Unassigned</option>{users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select>
      </Field>
      {error && <div className="sm:col-span-2 lg:col-span-4"><Notice tone="error">{error}</Notice></div>}
      <div className="sm:col-span-2 lg:col-span-4"><button type="submit" className="btn btn--ink">Create lead</button></div>
    </form>
  )
}
