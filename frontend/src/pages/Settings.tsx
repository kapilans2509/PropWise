import { Check, Circle } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Empty, Field, Notice, PageHead, Panel, Region, human, when } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../hooks/useAuth'
import { api, type User } from '../services/api'

interface Onboarding { agency: { name: string; primary_city: string; cities: string[]; rera_number: string | null; whatsapp_display_number: string | null; reply_signature: string | null } | null
  steps: { key: string; label: string; done: boolean; detail?: string }[] }

export default function Settings() {
  const { user } = useAuth()
  const admin = user?.role === 'admin'
  const ob = useApi<Onboarding>('/onboarding')
  return (
    <>
      <PageHead title="Settings" sub="Agency setup, team, data import and integrations." />
      <div className="grid grid-cols-1 gap-10 lg:grid-cols-2">
        <Panel title="Setup checklist">
          <Region q={ob}>
            {(d) => (
              <ol className="space-y-3">{d.steps.map((s) => (
                <li key={s.key} className="flex gap-3 text-sm">
                  {s.done ? <Check size={16} className="text-success mt-0.5 shrink-0" aria-label="Done" /> : <Circle size={16} className="text-muted mt-0.5 shrink-0" aria-label="Not done" />}
                  <span><span className="font-medium">{s.label}</span>{s.detail && <span className="block text-xs text-muted">{s.detail}</span>}</span>
                </li>))}
              </ol>
            )}
          </Region>
        </Panel>
        {admin && ob.data && <Agency initial={ob.data.agency} onSaved={ob.reload} />}
        <Import onDone={ob.reload} />
        {admin && <Team />}
        {admin && <Audit />}
      </div>
    </>
  )
}

function Agency({ initial, onSaved }: { initial: Onboarding['agency']; onSaved: () => void }) {
  const [msg, setMsg] = useState<{ tone: 'ok' | 'error'; text: string } | null>(null)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    try {
      await api('/onboarding/agency', { method: 'PUT', body: { ...f, cities: f.cities.split(',').map((s) => s.trim()).filter(Boolean),
        rera_number: f.rera_number || null, whatsapp_display_number: f.whatsapp_display_number || null, reply_signature: f.reply_signature || null } })
      setMsg({ tone: 'ok', text: 'Saved.' }); onSaved()
    } catch (err) { setMsg({ tone: 'error', text: (err as Error).message }) }
  }
  return (
    <Panel title="Business">
      <form onSubmit={submit} className="grid grid-cols-2 gap-3">
        <div className="col-span-2"><Field label="Agency name"><input className="input" name="name" required defaultValue={initial?.name} /></Field></div>
        <Field label="Primary city"><input className="input" name="primary_city" defaultValue={initial?.primary_city ?? 'Bengaluru'} /></Field>
        <Field label="Cities served" hint="Leads outside these are marked not suitable"><input className="input" name="cities" defaultValue={initial?.cities.join(', ') ?? 'Bengaluru, Chennai'} /></Field>
        <Field label="RERA agent number"><input className="input" name="rera_number" defaultValue={initial?.rera_number ?? ''} /></Field>
        <Field label="WhatsApp business number"><input className="input fig" name="whatsapp_display_number" defaultValue={initial?.whatsapp_display_number ?? ''} /></Field>
        <div className="col-span-2"><Field label="Reply sign-off"><input className="input" name="reply_signature" defaultValue={initial?.reply_signature ?? ''} placeholder="- Your name, Agency" /></Field></div>
        {msg && <div className="col-span-2"><Notice tone={msg.tone}>{msg.text}</Notice></div>}
        <div className="col-span-2"><button type="submit" className="btn btn--card">Save</button></div>
      </form>
    </Panel>
  )
}

function Import({ onDone }: { onDone: () => void }) {
  const [res, setRes] = useState<{ created: number; errors: { row: number; error: string }[] } | null>(null)
  const [err, setErr] = useState<string | null>(null)
  return (
    <Panel title="Import properties">
      <p className="text-sm text-muted mb-3">CSV columns: title, location, city, property_type, listing_type, price, bedrooms, bathrooms, area_sqft, amenities (separated by |), furnishing, availability, contact_name, contact_phone, description. A sample is in <code>scripts/sample_properties.csv</code>.</p>
      <form className="flex flex-wrap gap-2" onSubmit={async (e) => {
        e.preventDefault()
        setErr(null)
        try { setRes(await api('/properties/import', { form: new FormData(e.currentTarget) })); onDone() } catch (x) { setErr((x as Error).message) }
      }}>
        <label className="flex-1 min-w-[200px]"><span className="visually-hidden">CSV file</span><input className="input py-1.5" type="file" name="file" accept=".csv" required /></label>
        <button type="submit" className="btn btn--card">Import</button>
      </form>
      {err && <div className="mt-3"><Notice tone="error">{err}</Notice></div>}
      {res && <div className="mt-3 space-y-2"><Notice tone="ok">{res.created} listings imported.</Notice>
        {res.errors.map((e) => <p key={e.row} className="text-xs text-error">Row {e.row}: {e.error}</p>)}</div>}
    </Panel>
  )
}

function Team() {
  const users = useApi<User[]>('/users')
  const [err, setErr] = useState<string | null>(null)
  return (
    <Panel title="Team">
      <Region q={users}>
        {(list) => <table className="table mb-4"><tbody>{list.map((u) => <tr key={u.id}><td>{u.name}<span className="block text-xs text-muted">{u.email}</span></td><td>{u.role}</td></tr>)}</tbody></table>}
      </Region>
      <form className="grid grid-cols-2 gap-3" onSubmit={async (e) => {
        e.preventDefault()
        const form = e.currentTarget
        try { await api('/users', { body: Object.fromEntries(new FormData(form)) }); form.reset(); setErr(null); users.reload() } catch (x) { setErr((x as Error).message) }
      }}>
        <Field label="Name"><input className="input" name="name" required autoComplete="off" /></Field>
        <Field label="Email"><input className="input" name="email" type="email" required autoComplete="off" /></Field>
        <Field label="Temporary password" hint="8 or more characters; ask them to change it"><input className="input" name="password" type="password" minLength={8} required autoComplete="new-password" /></Field>
        <div className="flex items-end"><button type="submit" className="btn btn--card">Add broker</button></div>
        {err && <div className="col-span-2"><Notice tone="error">{err}</Notice></div>}
      </form>
    </Panel>
  )
}

function Audit() {
  const q = useApi<{ id: number; action: string; entity: string; entity_id: number | null; actor: string; created_at: string; detail: Record<string, unknown> }[]>('/audit-logs?limit=50')
  return (
    <Panel title="Audit log" className="lg:col-span-2">
      <Region q={q} empty={(d) => !d.length && <Empty title="No activity yet" />}>
        {(rows) => (
          <div className="overflow-x-auto"><table className="table min-w-[640px]">
            <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Record</th><th>Detail</th></tr></thead>
            <tbody>{rows.map((a) => (
              <tr key={a.id}><td className="whitespace-nowrap text-muted">{when(a.created_at)}</td><td>{a.actor}</td><td>{human(a.action.replace('.', ' '))}</td>
                <td className="fig text-xs">{a.entity}{a.entity_id ? ` #${a.entity_id}` : ''}</td>
                <td className="text-xs text-muted">{Object.entries(a.detail).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join('; ')}</td></tr>))}
            </tbody></table></div>
        )}
      </Region>
    </Panel>
  )
}
