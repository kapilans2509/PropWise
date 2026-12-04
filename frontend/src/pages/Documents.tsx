import { Upload } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Empty, Field, Notice, PageHead, Panel, Region, day, human } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { api, type Doc, type DocAnswer, type Property } from '../services/api'

const DOC_TYPES = ['brochure', 'floor_plan', 'description', 'ownership', 'other']

export default function Documents() {
  const [params] = useSearchParams()
  const [propertyId, setPropertyId] = useState(params.get('property') ?? '')
  const docs = useApi<Doc[]>(`/documents${propertyId ? `?property_id=${propertyId}` : ''}`)
  const props = useApi<Property[]>('/properties?limit=500')
  const [upMsg, setUpMsg] = useState<{ tone: 'ok' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [answer, setAnswer] = useState<DocAnswer | null>(null)
  const [askErr, setAskErr] = useState<string | null>(null)

  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    if (!propertyId) form.delete('property_id')
    setBusy(true)
    try {
      const d = await api<Doc>('/documents/upload', { form })
      setUpMsg({ tone: 'ok', text: `${d.filename} uploaded.${d.extracted.note ? ` ${d.extracted.note}` : ''}` })
      e.currentTarget?.reset()
      docs.reload()
    } catch (err) { setUpMsg({ tone: 'error', text: (err as Error).message }) } finally { setBusy(false) }
  }

  async function ask(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const question = String(new FormData(e.currentTarget).get('question'))
    setBusy(true)
    setAskErr(null)
    try { setAnswer(await api<DocAnswer>('/documents/query', { body: { question, property_id: propertyId ? Number(propertyId) : null } })) }
    catch (err) { setAskErr((err as Error).message) } finally { setBusy(false) }
  }

  return (
    <>
      <PageHead title="Documents" sub="Brochures, floor plans and property papers. Answers quote the documents and never stand in for a legal check." />
      <div className="max-w-xs mb-8">
        <Field label="Property"><select className="input" value={propertyId} onChange={(e) => { setPropertyId(e.target.value); setAnswer(null) }}>
          <option value="">All documents</option>{props.data?.map((p) => <option key={p.id} value={p.id}>{p.title} ({p.code})</option>)}
        </select></Field>
      </div>
      <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <Panel title="Ask the documents">
          <form onSubmit={ask} className="flex gap-2 mb-6">
            <label className="flex-1"><span className="visually-hidden">Question</span><input className="input" name="question" required minLength={3} placeholder="When is possession? What is the carpet area?" /></label>
            <button type="submit" className="btn btn--ink" disabled={busy}>Ask</button>
          </form>
          {askErr && <Notice tone="error">{askErr}</Notice>}
          {answer && (
            <div className="stock p-5 space-y-4">
              <p className={answer.answered ? '' : 'text-muted'}>{answer.answer}</p>
              {!!answer.missing.length && <ul className="text-sm space-y-1">{answer.missing.map((m) => <li key={m} className="border-l-2 border-error pl-3">{m}</li>)}</ul>}
              {!!answer.citations.length && (
                <div>
                  <p className="label">Sources</p>
                  <ol className="space-y-3 text-sm">{answer.citations.map((c, i) => (
                    <li key={i}><p className="font-medium">[{i + 1}] {c.filename}, page {c.page}</p><p className="text-muted line-clamp-3">{c.excerpt}</p></li>))}
                  </ol>
                </div>
              )}
              <p className="text-xs text-muted">Answered by {answer.provider === 'rules' ? 'keyword retrieval (no AI key set)' : answer.provider}.</p>
            </div>
          )}
        </Panel>

        <div className="space-y-10">
          <Panel title="Upload">
            <form onSubmit={upload} className="space-y-3">
              <Field label="File" hint="PDF, TXT, MD, PNG or JPG, up to 15 MB. Images are stored but not read (no OCR).">
                <input className="input py-1.5" type="file" name="file" required accept=".pdf,.txt,.md,.png,.jpg,.jpeg" />
              </Field>
              <Field label="Kind"><select className="input" name="doc_type">{DOC_TYPES.map((t) => <option key={t} value={t}>{human(t)}</option>)}</select></Field>
              <input type="hidden" name="property_id" value={propertyId} />
              {upMsg && <Notice tone={upMsg.tone}>{upMsg.text}</Notice>}
              <button type="submit" className="btn btn--card" disabled={busy}><Upload size={16} strokeWidth={1.75} aria-hidden /> Upload</button>
            </form>
          </Panel>
          <Panel title="Library">
            <Region q={docs} empty={(d) => !d.length && <Empty title="No documents yet" />}>
              {(list) => (
                <ul className="divide-y divide-rule">{list.map((d) => (
                  <li key={d.id} className="py-3 text-sm">
                    <p className="font-medium">{d.filename}</p>
                    <p className="text-xs text-muted">{human(d.doc_type)}, {(d.size_bytes / 1024).toFixed(0)} KB, {day(d.created_at)}</p>
                    {Object.entries(d.extracted).filter(([k]) => !['pages', 'note'].includes(k)).map(([k, v]) => (
                      <p key={k} className="text-xs mt-1"><span className="text-muted">{human(k)}: </span>{Array.isArray(v) ? v.join(', ') : String(v)}</p>))}
                  </li>))}
                </ul>
              )}
            </Region>
          </Panel>
        </div>
      </div>
    </>
  )
}
