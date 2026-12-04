import { Send } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Empty, Field, Notice, PageHead, Region, Tag, when } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { api, type Conversation, type Integrations, type Message } from '../services/api'

const SAMPLES = [
  'Hi, I am Meera. Looking to buy a 3 BHK in Hebbal, budget 1.5 to 1.7 Cr, need a pool. Can we visit this weekend?',
  'Need 2bhk on rent in HSR Layout, max 45k per month, moving next month',
  'Any plots in Devanahalli under 50 lakhs for investment?',
]

export default function Conversations() {
  const [params, setParams] = useSearchParams()
  const leadId = Number(params.get('lead')) || null
  const list = useApi<Conversation[]>('/whatsapp/conversations')
  const status = useApi<Integrations>('/whatsapp/status')
  const active = leadId ?? list.data?.[0]?.lead_id ?? null

  return (
    <>
      <PageHead title="Conversations" sub={status.data?.mode === 'live' ? 'Connected to the WhatsApp Cloud API.' : 'Simulation mode: messages below are created here, not received from WhatsApp.'} />
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
        <div className="space-y-8 min-w-0">
          <Region q={list} empty={(d) => !d.length && <Empty title="No conversations yet">Simulate an incoming message to see the full workflow.</Empty>}>
            {(convs) => (
              <ul className="border-t border-rule" aria-label="Conversations">
                {convs.map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => setParams({ lead: String(c.lead_id) })} aria-current={active === c.lead_id}
                      className={`w-full text-left px-3 py-3 border-b border-rule ${active === c.lead_id ? 'bg-paper-3' : 'hover:bg-paper-2'}`}>
                      <span className="flex justify-between gap-2 text-sm">
                        <span className="font-medium truncate">{c.lead_name ?? c.lead_phone}</span>
                        {c.pending_approvals > 0 && <span className="text-xs text-ink-2 shrink-0">{c.pending_approvals} to approve</span>}
                      </span>
                      <span className="block text-xs text-muted truncate mt-0.5">{c.last_message}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Region>
          {status.data?.mode !== 'live' && <Simulator onDone={(id) => { list.reload(); setParams({ lead: String(id) }) }} />}
        </div>
        {active ? <Thread key={active} leadId={active} /> : null}
      </div>
    </>
  )
}

function Thread({ leadId }: { leadId: number }) {
  const q = useApi<Message[]>(`/whatsapp/conversations/${leadId}/messages`)
  return (
    <section aria-label="Messages" className="min-w-0">
      <div className="flex items-center justify-between mb-4">
        <h2>Thread</h2>
        <Link to={`/leads/${leadId}`} className="text-sm">Open lead</Link>
      </div>
      <Region q={q} empty={(d) => !d.length && <Empty title="No messages" />}>
        {(msgs) => (
          <ol className="space-y-3 bg-paper-2 rounded-[8px] p-4 sm:p-6">
            {msgs.map((m) => (
              <li key={m.id} className={`flex ${m.direction === 'out' ? 'justify-end' : ''}`}>
                <div className={`max-w-[85%] sm:max-w-[70%] rounded-[8px] px-4 py-3 text-sm ${m.direction === 'out' ? 'stock' : 'bg-paper border border-rule'}`}>
                  <p className="whitespace-pre-wrap">{m.body}</p>
                  <p className="flex flex-wrap items-center gap-2 mt-2 text-xs text-muted">
                    <span>{when(m.created_at)}</span>
                    {m.direction === 'out' && <Tag value={m.status} />}
                    {m.direction === 'in' && m.simulated && <span>simulated</span>}
                  </p>
                  {m.error && <p className="text-xs text-error mt-1">{m.error}</p>}
                </div>
              </li>
            ))}
          </ol>
        )}
      </Region>
      <p className="text-xs text-muted mt-3">Replies are written in <Link to="/approvals">Approvals</Link>; delivery ticks appear only when WhatsApp confirms them.</p>
    </section>
  )
}

function Simulator({ onDone }: { onDone: (leadId: number) => void }) {
  const nav = useNavigate()
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ tone: 'error' | 'ok'; text: string; approval?: number } | null>(null)

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    setBusy(true)
    setMsg(null)
    try {
      const r = await api<{ lead_id: number; approval_id: number; status: string; matches: number }>('/whatsapp/simulate',
        { body: { phone: f.phone, name: f.name || null, text } })
      setMsg({ tone: 'ok', text: `Lead ${r.status.replace('_', ' ')}, ${r.matches} matching listings, reply drafted.`, approval: r.approval_id })
      setText('')
      onDone(r.lead_id)
    } catch (err) {
      setMsg({ tone: 'error', text: (err as Error).message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="border-t border-rule-2 pt-4 space-y-3">
      <h2>Simulate an incoming message</h2>
      <p className="text-xs text-muted">Runs the same extraction, qualification, matching and drafting as a real WhatsApp message.</p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Phone"><input className="input fig" name="phone" defaultValue={`9198${Math.floor(10000000 + Math.random() * 89999999)}`} inputMode="tel" required pattern="\+?\d{8,15}" /></Field>
        <Field label="Profile name"><input className="input" name="name" autoComplete="off" /></Field>
      </div>
      <Field label="Message"><textarea className="input min-h-[96px]" value={text} onChange={(e) => setText(e.target.value)} required maxLength={4000} /></Field>
      <div className="flex flex-wrap gap-2">
        {SAMPLES.map((s, i) => <button key={i} type="button" className="btn btn--quiet text-xs" onClick={() => setText(s)}>Sample {i + 1}</button>)}
      </div>
      {msg && <Notice tone={msg.tone}>{msg.text} {msg.approval && <button type="button" className="underline" onClick={() => nav('/approvals')}>Review the draft</button>}</Notice>}
      <button type="submit" className="btn btn--ink" disabled={busy || !text.trim()}><Send size={16} strokeWidth={1.75} aria-hidden /> {busy ? 'Processing' : 'Receive message'}</button>
    </form>
  )
}
