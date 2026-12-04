import { ArrowLeft, Sparkles, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { DemoTag, Empty, Field, Notice, Panel, Region, Tag, budget, human, inr, when } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { api, type Lead, type Match, type Message, type User } from '../services/api'
import { STATUSES, TYPES, leadPayload } from './Leads'

export default function LeadDetail() {
  const id = Number(useParams().id)
  const nav = useNavigate()
  const lead = useApi<Lead>(`/leads/${id}`)
  const users = useApi<User[]>('/users')
  const matches = useApi<Match[]>(`/leads/${id}/matches`)
  const msgs = useApi<Message[]>(`/leads/${id}/messages`)
  const [note, setNote] = useState<{ tone: 'ok' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  async function run(label: string, fn: () => Promise<string>) {
    setBusy(label)
    setNote(null)
    try { setNote({ tone: 'ok', text: await fn() }); lead.reload(); matches.reload() }
    catch (e) { setNote({ tone: 'error', text: (e as Error).message }) }
    finally { setBusy(null) }
  }

  return (
    <Region q={lead} rows={8}>
      {(l) => (
        <>
          <Link to="/leads" className="inline-flex items-center gap-1 text-sm text-muted mb-4"><ArrowLeft size={16} strokeWidth={1.75} aria-hidden /> Leads</Link>
          <header className="flex flex-wrap items-start justify-between gap-4 mb-8">
            <div>
              <h1 className="flex flex-wrap items-center gap-3">{l.name ?? 'Unnamed lead'} <Tag value={l.status} /> {l.is_demo && <DemoTag />}</h1>
              <p className="text-sm text-muted mt-1"><span className="fig">{l.phone ?? 'No phone'}</span>, from {l.source}, added {when(l.created_at)}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn btn--ink" disabled={!!busy} onClick={() => run('draft', async () => {
                await api('/agents/generate-response', { body: { lead_id: id } })
                return 'Reply drafted. It is waiting in Approvals.'
              })}><Sparkles size={16} strokeWidth={1.75} aria-hidden /> {busy === 'draft' ? 'Drafting' : 'Draft a reply'}</button>
              <button type="button" className="btn btn--card" disabled={!!busy} onClick={() => run('qualify', async () => {
                const r = await api<{ qualification: { status: string } }>('/agents/qualify', { body: { lead_id: id } })
                return `Re-qualified as ${human(r.qualification.status)}.`
              })}>Re-qualify</button>
              <button type="button" className="btn btn--card" disabled={!!busy} onClick={() => run('match', async () => {
                const r = await api<{ matches: Match[] }>('/agents/match', { body: { lead_id: id } })
                return `${r.matches.length} matching listings.`
              })}>Find matches</button>
            </div>
          </header>
          {note && <div className="mb-6"><Notice tone={note.tone}>{note.text} {note.text.includes('Approvals') && <Link to="/approvals">Open</Link>}</Notice></div>}

          <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
            <div className="space-y-10 min-w-0">
              <Panel title="Why this status">
                {l.qualification_reasons.length ? <ul className="text-sm list-disc pl-4 space-y-1 marker:text-rule-2">{l.qualification_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
                  : <p className="text-sm text-muted">Not qualified yet. Use Re-qualify.</p>}
              </Panel>
              <Panel title="Matching listings">
                <Region q={matches} empty={(d) => !d.length && <Empty title="No matches yet">Matching needs a location plus a budget or bedroom count.</Empty>}>
                  {(ms) => (
                    <table className="table">
                      <thead><tr><th>Property</th><th className="text-right">Price</th><th className="text-right">Fit</th></tr></thead>
                      <tbody>{ms.map((m) => (
                        <tr key={m.property_id}>
                          <td><span className="block">{m.title} <span className="fig text-xs text-muted">{m.code}</span></span>
                            <span className="text-xs text-muted">{m.reasons.join('; ')}</span>
                            {m.availability !== 'available' && <span className="block"><Tag value="failed">{human(m.availability)}</Tag></span>}</td>
                          <td className="text-right money">{inr(m.price, m.listing_type === 'rent')}</td>
                          <td className="text-right money">{Math.round(m.score)}</td>
                        </tr>))}
                      </tbody>
                    </table>
                  )}
                </Region>
              </Panel>
              <Panel title="Conversation" actions={<Link to={`/conversations?lead=${id}`} className="text-sm">Open thread</Link>}>
                <Region q={msgs} empty={(d) => !d.length && <Empty title="No WhatsApp messages" />}>
                  {(list) => (
                    <ol className="space-y-3 text-sm">{list.slice(-6).map((m) => (
                      <li key={m.id} className={m.direction === 'out' ? 'pl-6' : ''}>
                        <p className="text-xs text-muted">{m.direction === 'in' ? 'Customer' : 'You'}, {when(m.created_at)} {m.direction === 'out' && <Tag value={m.status} />}</p>
                        <p className="whitespace-pre-wrap">{m.body}</p>
                      </li>))}
                    </ol>
                  )}
                </Region>
              </Panel>
              <Notes lead={l} onAdded={lead.reload} />
            </div>

            <div className="space-y-10 min-w-0">
              <EditLead lead={l} users={users.data ?? []} onSaved={() => { lead.reload(); setNote({ tone: 'ok', text: 'Saved.' }) }} />
              <Schedule lead={l} matches={matches.data ?? []} />
              <Panel title="Danger zone">
                <button type="button" className="btn btn--danger" onClick={async () => {
                  if (!confirm(`Delete ${l.name ?? 'this lead'} and their conversation? This cannot be undone.`)) return
                  await api(`/leads/${id}`, { method: 'DELETE' })
                  nav('/leads')
                }}><Trash2 size={16} strokeWidth={1.75} aria-hidden /> Delete lead</button>
              </Panel>
            </div>
          </div>
        </>
      )}
    </Region>
  )
}

function EditLead({ lead: l, users, onSaved }: { lead: Lead; users: User[]; onSaved: () => void }) {
  const [error, setError] = useState<string | null>(null)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    try { await api(`/leads/${l.id}`, { method: 'PATCH', body: leadPayload(e.currentTarget) }); setError(null); onSaved() }
    catch (err) { setError((err as Error).message) }
  }
  return (
    <Panel title="Requirements">
      <form onSubmit={submit} className="grid grid-cols-2 gap-3">
        <Field label="Name"><input className="input" name="name" defaultValue={l.name ?? ''} /></Field>
        <Field label="Status"><select className="input" name="status" defaultValue={l.status}>{STATUSES.map((s) => <option key={s} value={s}>{human(s)}</option>)}</select></Field>
        <Field label="Location"><input className="input" name="location" defaultValue={l.location ?? ''} /></Field>
        <Field label="City"><input className="input" name="city" defaultValue={l.city ?? ''} /></Field>
        <Field label="Intent"><select className="input" name="intent" defaultValue={l.intent ?? ''}><option value="">Unknown</option><option value="buy">Buy</option><option value="rent">Rent</option></select></Field>
        <Field label="Type"><select className="input" name="property_type" defaultValue={l.property_type ?? ''}><option value="">Any</option>{TYPES.map((t) => <option key={t} value={t}>{human(t)}</option>)}</select></Field>
        <Field label="Bedrooms"><input className="input" name="bedrooms" type="number" min={0} max={10} defaultValue={l.bedrooms ?? ''} /></Field>
        <Field label="Timeline"><input className="input" name="timeline" defaultValue={l.timeline ?? ''} /></Field>
        <Field label="Budget from (₹)"><input className="input" name="budget_min" inputMode="numeric" defaultValue={l.budget_min ?? ''} /></Field>
        <Field label="Budget up to (₹)" hint={budget(l.budget_min, l.budget_max, l.intent === 'rent')}><input className="input" name="budget_max" inputMode="numeric" defaultValue={l.budget_max ?? ''} /></Field>
        <div className="col-span-2"><Field label="Amenities, comma separated"><input className="input" name="amenities" defaultValue={l.amenities.join(', ')} /></Field></div>
        <div className="col-span-2"><Field label="Other requirements"><input className="input" name="additional_requirements" defaultValue={l.additional_requirements ?? ''} /></Field></div>
        <div className="col-span-2"><Field label="Assigned broker">
          <select className="input" name="assigned_to_id" defaultValue={l.assigned_to_id ?? ''}><option value="">Unassigned</option>{users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select>
        </Field></div>
        {error && <div className="col-span-2"><Notice tone="error">{error}</Notice></div>}
        <div className="col-span-2"><button type="submit" className="btn btn--card">Save changes</button></div>
      </form>
    </Panel>
  )
}

function Notes({ lead, onAdded }: { lead: Lead; onAdded: () => void }) {
  const [body, setBody] = useState('')
  return (
    <Panel title="Notes">
      <ul className="space-y-3 mb-4 text-sm">
        {(lead.notes ?? []).map((n) => <li key={n.id}><p className="text-xs text-muted">{when(n.created_at)}</p><p className="whitespace-pre-wrap">{n.body}</p></li>)}
        {!lead.notes?.length && <li className="text-muted">No notes yet.</li>}
      </ul>
      <form className="flex gap-2" onSubmit={async (e) => { e.preventDefault(); await api(`/leads/${lead.id}/notes`, { body: { body } }); setBody(''); onAdded() }}>
        <label className="flex-1"><span className="visually-hidden">New note</span><input className="input" value={body} onChange={(e) => setBody(e.target.value)} placeholder="Add a note" /></label>
        <button type="submit" className="btn btn--card" disabled={!body.trim()}>Add</button>
      </form>
    </Panel>
  )
}

function Schedule({ lead, matches }: { lead: Lead; matches: Match[] }) {
  const [msg, setMsg] = useState<{ tone: 'ok' | 'error'; text: string } | null>(null)
  const tomorrow = new Date(Date.now() + 864e5).toISOString().slice(0, 11) + '11:00'
  async function post(path: string, body: unknown, ok: string) {
    try { await api(path, { body }); setMsg({ tone: 'ok', text: ok }) } catch (e) { setMsg({ tone: 'error', text: (e as Error).message }) }
  }
  return (
    <Panel title="Follow-up and site visit">
      <form className="grid grid-cols-2 gap-3 mb-6" onSubmit={(e) => {
        e.preventDefault(); const f = new FormData(e.currentTarget)
        post('/follow-ups', { lead_id: lead.id, due_at: new Date(String(f.get('due'))).toISOString(), note: f.get('note') || null }, 'Follow-up scheduled.')
      }}>
        <Field label="Follow up on"><input className="input" type="datetime-local" name="due" defaultValue={tomorrow} required /></Field>
        <Field label="Note"><input className="input" name="note" /></Field>
        <div className="col-span-2"><button type="submit" className="btn btn--card">Schedule follow-up</button></div>
      </form>
      {matches.length ? (
        <form className="grid grid-cols-2 gap-3" onSubmit={(e) => {
          e.preventDefault(); const f = new FormData(e.currentTarget)
          post('/site-visits', { lead_id: lead.id, property_id: Number(f.get('property')), scheduled_at: new Date(String(f.get('at'))).toISOString() }, 'Site visit booked.')
        }}>
          <Field label="Property"><select className="input" name="property">{matches.map((m) => <option key={m.property_id} value={m.property_id}>{m.title}</option>)}</select></Field>
          <Field label="Visit on"><input className="input" type="datetime-local" name="at" defaultValue={tomorrow} required /></Field>
          <div className="col-span-2"><button type="submit" className="btn btn--card">Book site visit</button></div>
        </form>
      ) : <p className="text-sm text-muted">Find matches to book a site visit.</p>}
      {msg && <div className="mt-4"><Notice tone={msg.tone}>{msg.text}</Notice></div>}
    </Panel>
  )
}
