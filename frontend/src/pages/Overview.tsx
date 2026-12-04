import { Link } from 'react-router-dom'
import { Empty, PageHead, Panel, Region, STATUS_TONE, human, inr, statusLabel, when } from '../components/ui'
import { useApi } from '../hooks/useApi'
import type { Approval, FollowUp, Lead } from '../services/api'

export interface OverviewData {
  includes_demo_data: boolean; demo_leads: number; demo_properties: number; total_leads: number; new_leads: number; qualified_leads: number
  high_intent_leads: number; converted_leads: number; conversion_rate: number | null; properties_listed: number; properties_matched: number
  pending_follow_ups: number; site_visits_scheduled: number; pending_approvals: number; summary: string[]
  leads_by_status: Record<string, number>
  recent_activity: { action: string; entity: string; entity_id: number | null; actor: string; created_at: string }[]
  [k: string]: unknown
}

/** A stat card: label, figure, and the page it opens. Numbers only, no decoration. */
export function Stat({ label, value, to }: { label: string; value: string | number | null; to?: string }) {
  return (
    <div className={`card relative px-5 py-4 transition-colors ${to ? 'hover:bg-paper' : ''}`}>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="money text-[1.875rem] leading-none mt-3 text-ink">{value ?? '-'}</dd>
      {to && <Link to={to} className="absolute inset-0 rounded-[12px]" aria-label={label} />}
    </div>
  )
}

// Pipeline order: where a lead starts to where it ends. Closed outcomes sit at the end, quietly.
const STAGES = ['new', 'follow_up', 'qualified', 'high_intent', 'converted', 'not_suitable', 'lost']
const STAGE_FILL: Record<string, string> = {
  hot: 'var(--tone-hot)', ink: 'var(--tone-ink)', wait: 'var(--tone-wait)', good: 'var(--tone-good)', new: 'var(--tone-new)', off: 'var(--color-paper-3)',
}

/** The moment: every lead in the workspace, laid out by where it stands. */
function Pipeline({ byStatus, total }: { byStatus: Record<string, number>; total: number }) {
  const stages = STAGES.map((s) => ({ s, n: byStatus[s] ?? 0 })).filter((x) => x.n > 0)
  const hot = byStatus.high_intent ?? 0
  return (
    <section className="card p-6 mb-10" aria-labelledby="pipeline-title">
      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-5">
        <h2 id="pipeline-title">Lead pipeline</h2>
        <p className="text-sm text-muted">{total} leads, <span className="text-ink font-medium">{hot} ready for a site visit</span></p>
      </div>
      <div className="flex h-12 w-full overflow-hidden rounded-[10px] gap-[2px] bg-paper-2" role="img"
        aria-label={stages.map(({ s, n }) => `${statusLabel(s)} ${n}`).join(', ')}>
        {stages.map(({ s, n }) => (
          <div key={s} style={{ flexGrow: n, background: STAGE_FILL[STATUS_TONE[s]] }} title={`${statusLabel(s)}: ${n}`} />
        ))}
      </div>
      <ul className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-x-6 gap-y-4 mt-5">
        {STAGES.map((s) => (
          <li key={s}>
            <Link to={`/leads?status=${s}`} className="no-underline group block">
              <span className="status text-muted group-hover:text-ink"><span className="dot" data-tone={STATUS_TONE[s]} aria-hidden />{statusLabel(s)}</span>
              <span className="block money text-xl mt-1 pl-4">{byStatus[s] ?? 0}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Overview() {
  const o = useApi<OverviewData>('/analytics/overview')
  const approvals = useApi<Approval[]>('/approvals')
  const hot = useApi<Lead[]>('/leads?status=high_intent&limit=6')
  const follow = useApi<FollowUp[]>('/follow-ups')
  const today = new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })

  return (
    <>
      <PageHead title="Overview" sub={o.data?.includes_demo_data && o.data.demo_leads
        ? `${today}. Includes ${o.data.demo_leads} demo leads and ${o.data.demo_properties} demo listings.` : today} />
      <Region q={o} rows={3}>
        {(d) => (
          <>
            <dl className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
              <Stat label="Waiting for your approval" value={d.pending_approvals} to="/approvals" />
              <Stat label="High-intent leads" value={d.high_intent_leads} to="/leads?status=high_intent" />
              <Stat label="Follow-ups pending" value={d.pending_follow_ups} to="/follow-ups" />
              <Stat label="Site visits booked" value={d.site_visits_scheduled} to="/follow-ups" />
            </dl>
            <Pipeline byStatus={d.leads_by_status} total={d.total_leads} />
          </>
        )}
      </Region>

      <div className="grid grid-cols-1 gap-x-10 gap-y-10 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Panel title="Replies waiting for you" actions={<Link to="/approvals" className="text-sm">Open approvals</Link>}>
          <Region q={approvals} empty={(d) => !d.length && <Empty title="Nothing waiting">Drafts appear here when customers message you.</Empty>}>
            {(list) => (
              <ul className="divide-y divide-rule">
                {list.slice(0, 5).map((a) => (
                  <li key={a.id}>
                    <Link to="/approvals" className="no-underline block group py-3">
                      <span className="flex justify-between gap-3"><span className="font-medium group-hover:underline">{a.lead_name ?? a.lead_phone}</span><span className="text-sm text-muted shrink-0">{when(a.created_at)}</span></span>
                      <span className="block text-sm text-muted truncate mt-1">{a.context.customer_message ?? a.draft}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Region>
        </Panel>

        <Panel title="High intent" actions={<Link to="/leads?status=high_intent" className="text-sm">All leads</Link>}>
          <Region q={hot} empty={(d) => !d.length && <Empty title="No high-intent leads right now" />}>
            {(list) => (
              <ul className="divide-y divide-rule">
                {list.map((l) => (
                  <li key={l.id} className="py-3 flex justify-between gap-3">
                    <span className="min-w-0">
                      <Link to={`/leads/${l.id}`} className="font-medium">{l.name ?? l.phone}</Link>
                      <span className="block text-sm text-muted truncate">{[l.bedrooms && `${l.bedrooms} BHK`, l.location].filter(Boolean).join(', ')}</span>
                    </span>
                    <span className="money">{l.budget_max ? inr(l.budget_max, l.intent === 'rent') : '-'}</span>
                  </li>
                ))}
              </ul>
            )}
          </Region>
        </Panel>

        <Panel title="Follow-ups due">
          <Region q={follow} empty={(d) => !d.length && <Empty title="No follow-ups scheduled">Schedule one from a lead's page.</Empty>}>
            {(list) => (
              <ul className="divide-y divide-rule">
                {list.slice(0, 6).map((f) => (
                  <li key={f.id} className="py-3 flex justify-between gap-3">
                    <Link to={`/leads/${f.lead_id}`}>{f.lead_name}</Link>
                    <span className={`text-sm tabular-nums ${new Date(f.due_at) < new Date() ? 'text-error' : 'text-muted'}`}>{when(f.due_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Region>
        </Panel>

        <Panel title="Recent activity">
          <Region q={o} empty={(d) => !d.recent_activity.length && <Empty title="No activity yet" />}>
            {(d) => (
              <ul className="divide-y divide-rule">
                {d.recent_activity.slice(0, 8).map((a, i) => (
                  <li key={i} className="py-2.5 flex justify-between gap-3 text-sm">
                    <span><span className="text-ink">{a.actor}</span> <span className="text-muted">{human(a.action.replace('.', ' '))}</span></span>
                    <span className="text-muted shrink-0">{when(a.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Region>
        </Panel>
      </div>
      {o.data && !!o.data.summary.length && (
        <Panel title="Summary" className="mt-10"><ul className="space-y-1.5">{o.data.summary.map((s) => <li key={s}>{s}</li>)}</ul></Panel>
      )}
    </>
  )
}
