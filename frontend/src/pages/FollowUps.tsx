import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Empty, Notice, PageHead, Panel, Region, Tag, when } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { api, type FollowUp, type SiteVisit } from '../services/api'

export default function FollowUps() {
  const [params, setParams] = useSearchParams()
  const status = params.get('status') ?? 'pending'
  const fu = useApi<FollowUp[]>(`/follow-ups?status=${status}`)
  const visits = useApi<SiteVisit[]>('/site-visits')
  const nav = useNavigate()
  const [msg, setMsg] = useState<{ tone: 'ok' | 'error'; text: string } | null>(null)

  async function act(fn: () => Promise<unknown>, ok: string, after: () => void) {
    try { await fn(); setMsg({ tone: 'ok', text: ok }); after() } catch (e) { setMsg({ tone: 'error', text: (e as Error).message }) }
  }

  return (
    <>
      <PageHead title="Follow-ups and visits" sub="Schedule these from a lead's page. Drafted follow-ups go to Approvals like any other reply." />
      {msg && <div className="mb-6"><Notice tone={msg.tone}>{msg.text}</Notice></div>}
      <div className="grid grid-cols-1 gap-10 lg:grid-cols-2">
        <Panel title="Follow-ups" actions={
          <select aria-label="Show" className="input w-auto" value={status} onChange={(e) => setParams({ status: e.target.value })}>
            <option value="pending">Pending</option><option value="done">Done</option><option value="all">All</option>
          </select>}>
          <Region q={fu} empty={(d) => !d.length && <Empty title={status === 'pending' ? 'Nothing pending.' : 'None yet'} />}>
            {(list) => (
              <ul className="divide-y divide-rule">
                {list.map((f) => {
                  const overdue = f.status === 'pending' && new Date(f.due_at) < new Date()
                  return (
                    <li key={f.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0">
                        <Link to={`/leads/${f.lead_id}`} className="font-medium text-sm">{f.lead_name}</Link>
                        <p className={`text-sm tabular-nums ${overdue ? 'text-error' : 'text-muted'}`}>{overdue ? 'Overdue, ' : ''}{when(f.due_at)}</p>
                        {f.note && <p className="text-sm mt-1">{f.note}</p>}
                      </div>
                      {f.status === 'pending' ? (
                        <div className="flex gap-2">
                          <button type="button" className="btn btn--card" onClick={() => act(() => api(`/follow-ups/${f.id}/draft`, { body: {} }), 'Follow-up drafted for approval.', () => nav('/approvals'))}>Draft message</button>
                          <button type="button" className="btn btn--quiet" onClick={() => act(() => api(`/follow-ups/${f.id}/complete`, { body: {} }), 'Marked done.', fu.reload)}>Mark done</button>
                        </div>
                      ) : <Tag value={f.status} />}
                    </li>
                  )
                })}
              </ul>
            )}
          </Region>
        </Panel>

        <Panel title="Site visits">
          <Region q={visits} empty={(d) => !d.length && <Empty title="No visits booked" />}>
            {(list) => (
              <table className="table">
                <thead><tr><th>When</th><th>Lead and property</th><th>Status</th></tr></thead>
                <tbody>{list.map((v) => (
                  <tr key={v.id}>
                    <td className="tabular-nums whitespace-nowrap">{when(v.scheduled_at)}<span className="block text-xs text-muted">{v.calendar_provider === 'google' ? 'Google Calendar' : 'Local calendar'}</span></td>
                    <td><Link to={`/leads/${v.lead_id}`}>{v.lead_name}</Link><span className="block text-xs text-muted">{v.property_title}</span></td>
                    <td>
                      <label><span className="visually-hidden">Visit status</span>
                        <select className="input w-auto" value={v.status} onChange={(e) => act(() => api(`/site-visits/${v.id}`, { method: 'PATCH', body: { status: e.target.value } }), 'Visit updated.', visits.reload)}>
                          <option value="scheduled">Scheduled</option><option value="completed">Completed</option><option value="no_show">No show</option><option value="cancelled">Cancelled</option>
                        </select>
                      </label>
                    </td>
                  </tr>))}
                </tbody>
              </table>
            )}
          </Region>
        </Panel>
      </div>
    </>
  )
}
