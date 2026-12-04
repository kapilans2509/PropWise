import { Check, Pencil, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Empty, Notice, PageHead, Region, Tag, human, inr, statusLabel, when } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { api, qs, type Approval } from '../services/api'

const TABS = [['pending', 'Waiting'], ['simulated', 'Simulated'], ['sent', 'Sent'], ['failed', 'Failed'], ['rejected', 'Rejected']] as const

export default function Approvals() {
  const [params, setParams] = useSearchParams()
  const status = params.get('status') ?? 'pending'
  const q = useApi<Approval[]>(`/approvals${qs({ status })}`)
  const [selected, setSelected] = useState<number | null>(null)
  const current = q.data?.find((a) => a.id === selected) ?? q.data?.[0]

  return (
    <>
      <PageHead title="Approvals" sub="Nothing reaches a customer until you approve it. Edit the draft, then approve to send, or reject." />
      <div role="tablist" className="flex gap-1 overflow-x-auto overflow-y-hidden border-b border-rule mb-6">
        {TABS.map(([v, label]) => (
          <button key={v} type="button" role="tab" aria-selected={status === v} onClick={() => { setParams({ status: v }); setSelected(null) }}
            className={`px-3 min-h-9 text-sm border-b-2 -mb-px whitespace-nowrap ${status === v ? 'border-ink text-ink font-medium' : 'border-transparent text-muted hover:text-ink'}`}>
            {label}
          </button>
        ))}
      </div>
      <Region q={q} rows={6} empty={(d) => !d.length && (
        <Empty title={status === 'pending' ? 'No drafts waiting' : `No ${human(status)} replies.`}>
          {status === 'pending' && <>New WhatsApp messages create drafts here. Try one from <Link to="/conversations" className="underline">Conversations</Link> with a simulated message.</>}
        </Empty>)}>
        {(list) => (
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,300px)_minmax(0,1fr)]">
            <ul className="flex flex-col border-t border-rule" aria-label="Drafts">
              <AnimatePresence initial={false}>
              {list.map((a) => (
                <motion.li key={a.id} layout exit={{ opacity: 0, x: -24 }} transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}>
                  <button type="button" onClick={() => setSelected(a.id)} aria-current={current?.id === a.id}
                    className={`w-full text-left px-3 py-3 border-b border-rule transition-colors ${current?.id === a.id ? 'bg-paper-3' : 'hover:bg-paper-2'}`}>
                    <span className="flex items-center justify-between gap-2">
                      <span className="font-medium text-sm truncate">{a.lead_name ?? a.lead_phone}</span>
                      <span className="text-xs text-muted shrink-0">{when(a.created_at)}</span>
                    </span>
                    <span className="block text-xs text-muted mt-1 truncate">{a.context.customer_message ?? (a.kind === 'follow_up' ? 'Follow-up' : '')}</span>
                  </button>
                </motion.li>
              ))}
              </AnimatePresence>
            </ul>
            {current && <Desk key={current.id} a={current} onDone={() => { setSelected(null); q.reload() }} />}
          </div>
        )}
      </Region>
    </>
  )
}

/** The signature object: what the customer said, what the agents found, and the reply on paper. */
function Desk({ a, onDone }: { a: Approval; onDone: () => void }) {
  const [text, setText] = useState(a.final_text ?? a.draft)
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState<'approve' | 'reject' | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => setText(a.final_text ?? a.draft), [a])
  const pending = a.status === 'pending'
  const qual = a.context.qualification

  async function act(kind: 'approve' | 'reject') {
    setBusy(kind)
    setError(null)
    try {
      await api(`/approvals/${a.id}/${kind}`, { body: kind === 'approve' ? { text } : {} })
      onDone()
    } catch (e) {
      setError((e as Error).message)
      setBusy(null)
    }
  }

  return (
    <article className="grid grid-cols-1 gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] items-start">
      {/* left: the evidence behind the draft */}
      <div className="space-y-6 min-w-0">
        {qual && (
          <section>
            <h3 className="text-sm font-medium text-muted mb-2">Why this lead</h3>
            <p className="mb-3"><Tag value={qual.status} /></p>
            <ul className="space-y-1.5 list-disc pl-5 marker:text-rule-2">{qual.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            {!!qual.missing_fields.length && <p className="text-sm text-muted mt-3">Still unknown: {qual.missing_fields.join(', ')}</p>}
          </section>
        )}
        {!!a.context.matches?.length && (
          <section>
            <h3 className="text-sm font-medium text-muted mb-2">Matched from your inventory</h3>
            <table className="table">
              <thead><tr><th>Property</th><th className="text-right">Price</th><th className="text-right">Fit</th></tr></thead>
              <tbody>
                {a.context.matches.map((m) => (
                  <tr key={m.property_id} title={m.reasons.join('\n')}>
                    <td><span className="block font-medium">{m.title}</span><span className="text-sm text-muted">{m.reasons[0] ?? m.location}</span></td>
                    <td className="text-right money">{inr(m.price, m.listing_type === 'rent')}</td>
                    <td className="text-right money">{Math.round(m.score)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
        {a.context.unsupported_type && <Notice>They sent a {a.context.unsupported_type}, which PropWise cannot read yet. Open it in WhatsApp.</Notice>}
      </div>

      {/* right, the moment: the conversation as the customer will see it */}
      <section className="card overflow-hidden min-w-0" aria-label="WhatsApp reply">
        <header className="flex items-center gap-3 px-5 py-3 border-b border-rule">
          <span className="grid place-items-center size-9 rounded-full bg-paper-3 font-medium text-ink-2" aria-hidden>
            {(a.lead_name ?? '#').charAt(0).toUpperCase()}
          </span>
          <span className="min-w-0 flex-1">
            <Link to={`/leads/${a.lead_id}`} className="block font-medium truncate">{a.lead_name ?? 'Unnamed lead'}</Link>
            <span className="fig text-sm text-muted">{a.lead_phone}</span>
          </span>
          {pending ? <Tag value="pending">Draft</Tag> : <Tag value={a.status} />}
        </header>

        <div className="px-4 py-5 sm:px-6 space-y-3" style={{ background: 'var(--color-chat)' }}>
          {a.context.customer_message && (
            <div className="max-w-[85%] rounded-[12px] rounded-tl-[4px] px-4 py-2.5 bubble" style={{ background: 'var(--color-bubble-in)' }}>
              <p className="whitespace-pre-wrap">{a.context.customer_message}</p>
              <p className="text-xs text-muted text-right mt-1">{when(a.created_at)}</p>
            </div>
          )}
          <div className="ml-auto max-w-[92%] rounded-[12px] rounded-tr-[4px] px-4 py-3 bubble" style={{ background: 'var(--color-bubble-out)' }}>
            {editing && pending ? (
              <label className="block">
                <span className="visually-hidden">Reply text</span>
                <textarea className="input min-h-[240px] bg-cotton" value={text} onChange={(e) => setText(e.target.value)} maxLength={4096} />
              </label>
            ) : (
              <p className="leading-relaxed whitespace-pre-wrap">{text}</p>
            )}
            <p className="text-xs text-muted text-right mt-1">
              {pending ? 'Draft, not sent' : a.status === 'simulated' ? 'Simulation, not sent to WhatsApp' : statusLabel(a.status)}
            </p>
          </div>
        </div>

        {(a.error || error) && <div className="px-5 pt-4 space-y-2">{a.error && <Notice tone="error">{a.error}</Notice>}{error && <Notice tone="error">{error}</Notice>}</div>}
        {pending && (
          <footer className="flex flex-wrap gap-2 px-5 py-4">
            <button type="button" className="btn btn--ink" disabled={!!busy || !text.trim()} onClick={() => act('approve')}>
              <Check size={16} strokeWidth={1.75} aria-hidden /> {busy === 'approve' ? 'Sending' : 'Approve and send'}
            </button>
            <button type="button" className="btn btn--card" onClick={() => setEditing(!editing)} disabled={!!busy}>
              <Pencil size={16} strokeWidth={1.75} aria-hidden /> {editing ? 'Preview' : 'Edit'}
            </button>
            <button type="button" className="btn btn--quiet ml-auto" onClick={() => act('reject')} disabled={!!busy}>
              <X size={16} strokeWidth={1.75} aria-hidden /> Reject
            </button>
          </footer>
        )}
      </section>
    </article>
  )
}
