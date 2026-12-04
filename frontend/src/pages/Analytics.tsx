import { useSearchParams } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Empty, PageHead, Panel, Region, human } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { Stat, type OverviewData } from './Overview'

type Full = OverviewData & {
  leads_trend: { date: string; leads: number }[]; leads_by_status: Record<string, number>; follow_up_completion_rate: number | null
  approval_rate: number | null; median_minutes_to_first_reply: number | null; avg_match_score: number | null; leads_with_matches: number
  site_visits_completed: number; properties_available: number
}
interface AgentRow { agent: string; provider: string; status: string; runs: number; avg_latency_ms: number; input_tokens: number | null; output_tokens: number | null }

const axis = { fontSize: 12, fill: 'var(--color-muted)' }
const pct = (v: number | null) => (v === null ? null : `${v}%`)

export default function Analytics() {
  const [params, setParams] = useSearchParams()
  const demo = params.get('demo') !== 'off'
  const q = useApi<Full>(`/analytics/overview?include_demo=${demo}`)
  const agents = useApi<AgentRow[]>('/analytics/agents')

  return (
    <>
      <PageHead title="Analytics" sub="Every figure is counted from records in this workspace." actions={
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={demo} onChange={(e) => setParams(e.target.checked ? {} : { demo: 'off' })} className="size-4 accent-[var(--color-ink)]" />
          Include demo data
        </label>} />
      <Region q={q} rows={6}>
        {(d) => (
          <>
            <dl className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 mb-10">
              <Stat label="Total leads" value={d.total_leads} />
              <Stat label="New" value={d.new_leads} />
              <Stat label="Qualified" value={d.qualified_leads} />
              <Stat label="High intent" value={d.high_intent_leads} />
              <Stat label="Converted" value={d.converted_leads} />
              <Stat label="Conversion rate" value={pct(d.conversion_rate)} />
              <Stat label="Listings" value={d.properties_listed} />
              <Stat label="Listings matched" value={d.properties_matched} />
              <Stat label="Pending follow-ups" value={d.pending_follow_ups} />
              <Stat label="Visits scheduled" value={d.site_visits_scheduled} />
            </dl>
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
              <Panel title="New leads, last 14 days">
                {d.total_leads ? (
                  <div className="h-64" role="img" aria-label={`New leads per day; ${d.leads_trend.reduce((s, x) => s + x.leads, 0)} in 14 days`}>
                    <ResponsiveContainer>
                      <BarChart data={d.leads_trend} margin={{ left: -24, right: 4, top: 8 }}>
                        <CartesianGrid vertical={false} stroke="var(--color-rule)" />
                        <XAxis dataKey="date" tick={axis} tickLine={false} axisLine={{ stroke: 'var(--color-rule-2)' }} tickFormatter={(v: string) => v.slice(8)} />
                        <YAxis tick={axis} tickLine={false} axisLine={false} allowDecimals={false} />
                        <Tooltip cursor={{ fill: 'var(--color-paper-2)' }} contentStyle={{ background: 'var(--color-cotton)', border: '1px solid var(--color-rule-2)', borderRadius: 6, fontSize: 13 }} />
                        <Bar dataKey="leads" name="Leads" fill="var(--color-ink-2)" radius={[3, 3, 0, 0]} maxBarSize={28} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : <Empty title="No leads yet" />}
              </Panel>
              <Panel title="Leads by status">
                <table className="table"><tbody>
                  {Object.entries(d.leads_by_status).sort((a, b) => b[1] - a[1]).map(([s, n]) => (
                    <tr key={s}><td className="whitespace-nowrap">{human(s)}</td><td className="text-right money w-16">{n}</td>
                      <td className="w-1/2"><div className="h-2 rounded-full bg-ink-2" style={{ width: `${(n / Math.max(1, d.total_leads)) * 100}%` }} /></td></tr>))}
                </tbody></table>
              </Panel>
              <Panel title="Operations">
                <dl className="grid grid-cols-2 gap-y-4 text-sm">
                  {[['Median minutes from first message to approved reply', d.median_minutes_to_first_reply],
                    ['Follow-up completion', pct(d.follow_up_completion_rate)], ['Drafts approved (vs rejected)', pct(d.approval_rate)],
                    ['Average match score', d.avg_match_score], ['Leads with at least one match', d.leads_with_matches], ['Site visits completed', d.site_visits_completed]]
                    .map(([k, v]) => <div key={String(k)}><dt className="text-xs text-muted">{k}</dt><dd className="money text-lg">{v ?? 'Not enough data'}</dd></div>)}
                </dl>
              </Panel>
              <Panel title="Agent runs">
                <Region q={agents} empty={(rows) => !rows.length && <Empty title="No agent runs yet" />}>
                  {(rows) => (
                    <div className="overflow-x-auto"><table className="table">
                      <thead><tr><th>Agent</th><th>Provider</th><th className="text-right">Runs</th><th className="text-right">Avg ms</th><th className="text-right">Tokens</th></tr></thead>
                      <tbody>{rows.map((r) => (
                        <tr key={r.agent + r.provider + r.status}><td>{human(r.agent)}{r.status !== 'ok' && <span className="block text-xs text-error">{r.status}</span>}</td>
                          <td>{r.provider}</td><td className="text-right tabular-nums">{r.runs}</td><td className="text-right tabular-nums">{r.avg_latency_ms}</td>
                          <td className="text-right tabular-nums">{r.input_tokens || r.output_tokens ? `${r.input_tokens ?? 0} / ${r.output_tokens ?? 0}` : '-'}</td></tr>))}
                      </tbody></table></div>
                  )}
                </Region>
              </Panel>
            </div>
          </>
        )}
      </Region>
    </>
  )
}
