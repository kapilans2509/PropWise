import { LayoutGrid, Plus, Rows3, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { DemoTag, Empty, Field, Notice, PageHead, Panel, Region, Tag, human, inr } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { api, qs, type Doc, type Property } from '../services/api'
import { TYPES } from './Leads'

export default function Properties() {
  const [params, setParams] = useSearchParams()
  const f = Object.fromEntries(params) as Record<string, string>
  const { view = 'cards', ...filters } = f
  const q = useApi<Property[]>(`/properties${qs(filters)}`)
  const [adding, setAdding] = useState(false)
  const set = (k: string, v: string) => { const p = new URLSearchParams(params); if (v) p.set(k, v); else p.delete(k); setParams(p, { replace: true }) }

  return (
    <>
      <PageHead title="Inventory" sub={q.data ? `${q.data.length} listings` : undefined} actions={<>
        <div role="group" aria-label="View" className="flex">
          <button type="button" aria-pressed={view === 'cards'} className={`btn btn--quiet ${view === 'cards' ? 'bg-paper-3' : ''}`} onClick={() => set('view', '')}><LayoutGrid size={16} strokeWidth={1.75} aria-hidden /><span className="visually-hidden">Cards</span></button>
          <button type="button" aria-pressed={view === 'table'} className={`btn btn--quiet ${view === 'table' ? 'bg-paper-3' : ''}`} onClick={() => set('view', 'table')}><Rows3 size={16} strokeWidth={1.75} aria-hidden /><span className="visually-hidden">Table</span></button>
        </div>
        <button type="button" className="btn btn--ink" onClick={() => setAdding(!adding)}><Plus size={16} strokeWidth={1.75} aria-hidden /> Add listing</button>
      </>} />
      {adding && <div className="border-y border-rule-2 py-5 mb-8"><PropertyForm onSaved={() => { setAdding(false); q.reload() }} /></div>}

      <div className="grid gap-3 grid-cols-2 md:grid-cols-6 mb-6 items-end">
        <div className="col-span-2"><Field label="Search"><input className="input" type="search" placeholder="Title, ID or area" defaultValue={f.q} onChange={(e) => set('q', e.target.value)} /></Field></div>
        <Field label="City"><select className="input" value={f.city ?? ''} onChange={(e) => set('city', e.target.value)}><option value="">All</option><option>Bengaluru</option><option>Chennai</option><option>Hyderabad</option><option>Pune</option><option>Mumbai</option></select></Field>
        <Field label="Listing"><select className="input" value={f.listing_type ?? ''} onChange={(e) => set('listing_type', e.target.value)}><option value="">All</option><option value="sale">Sale</option><option value="rent">Rent</option></select></Field>
        <Field label="Min price (₹)"><input className="input" inputMode="numeric" defaultValue={f.min_price} onChange={(e) => set('min_price', e.target.value.replace(/\D/g, ''))} /></Field>
        <Field label="Max price (₹)"><input className="input" inputMode="numeric" defaultValue={f.max_price} onChange={(e) => set('max_price', e.target.value.replace(/\D/g, ''))} /></Field>
      </div>

      <Region q={q} rows={6} empty={(d) => !d.length && <Empty title="No listings match">Add a listing, or import a CSV from Settings.</Empty>}>
        {(props) => view === 'table' ? (
          <div className="overflow-x-auto">
            <table className="table min-w-[820px]">
              <thead><tr><th>Listing</th><th>Area</th><th>Config</th><th className="text-right">Size</th><th className="text-right">Price</th><th>Status</th></tr></thead>
              <tbody>{props.map((p) => (
                <tr key={p.id}>
                  <td className="sticky left-0 bg-paper"><Link to={`/properties/${p.id}`} className="font-medium">{p.title}</Link> {p.is_demo && <DemoTag />}<span className="block fig text-xs text-muted">{p.code}</span></td>
                  <td>{p.location}<span className="block text-xs text-muted">{p.city}</span></td>
                  <td>{p.bedrooms ? `${p.bedrooms} BHK ` : ''}{human(p.property_type)}</td>
                  <td className="text-right tabular-nums">{p.area_sqft ? `${p.area_sqft.toLocaleString('en-IN')} sq ft` : '-'}</td>
                  <td className="text-right money">{inr(p.price, p.listing_type === 'rent')}</td>
                  <td>{p.availability === 'available' ? <span className="text-sm">Available</span> : <Tag value="cancelled">{human(p.availability)}</Tag>}</td>
                </tr>))}
              </tbody>
            </table>
          </div>
        ) : (
          <ul className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
            {props.map((p) => <li key={p.id}><PropertyCard p={p} /></li>)}
          </ul>
        )}
      </Region>
    </>
  )
}

function PropertyCard({ p }: { p: Property }) {
  return (
    <Link to={`/properties/${p.id}`} className="stock block p-5 no-underline h-full transition-shadow hover:shadow-[var(--edge-stock),var(--cast-stock-lift)]">
      <div className="flex items-start justify-between gap-3">
        <p className="fig text-xs text-muted">{p.code}</p>
        <div className="flex gap-1.5">{p.is_demo && <DemoTag />}{p.listing_type === 'rent' && <span className="tag">For rent</span>}</div>
      </div>
      <p className="money text-[1.75rem] leading-none mt-4 tracking-[-0.01em]">{inr(p.price, p.listing_type === 'rent')}</p>
      <h3 className="mt-3 text-base">{p.title}</h3>
      <p className="text-sm text-muted">{p.location}, {p.city}</p>
      <dl className="grid grid-cols-3 gap-2 mt-5 pt-4 border-t border-rule text-sm">
        <div><dt className="text-xs text-muted">Config</dt><dd>{p.bedrooms ? `${p.bedrooms} BHK` : human(p.property_type)}</dd></div>
        <div><dt className="text-xs text-muted">Size</dt><dd className="tabular-nums">{p.area_sqft ? `${p.area_sqft.toLocaleString('en-IN')} ft²` : '-'}</dd></div>
        <div><dt className="text-xs text-muted">Status</dt><dd>{p.availability === 'available' ? 'Available' : human(p.availability)}</dd></div>
      </dl>
    </Link>
  )
}

export function PropertyDetail() {
  const id = Number(useParams().id)
  const nav = useNavigate()
  const p = useApi<Property>(`/properties/${id}`)
  const docs = useApi<Doc[]>(`/documents?property_id=${id}`)
  const [editing, setEditing] = useState(false)
  return (
    <Region q={p}>
      {(prop) => (
        <>
          <Link to="/properties" className="text-sm text-muted">Inventory</Link>
          <PageHead title={prop.title} sub={<><span className="fig">{prop.code}</span>, {prop.location}, {prop.city}</>} actions={<>
            <button type="button" className="btn btn--card" onClick={() => setEditing(!editing)}>{editing ? 'Close editor' : 'Edit'}</button>
            <button type="button" className="btn btn--danger" onClick={async () => {
              if (!confirm(`Delete ${prop.title}? Matches and visits for it are removed too.`)) return
              await api(`/properties/${id}`, { method: 'DELETE' }); nav('/properties')
            }}><Trash2 size={16} strokeWidth={1.75} aria-hidden /> Delete</button></>} />
          {prop.is_demo && <div className="mb-6"><Notice>This is a demo listing, not a real property.</Notice></div>}
          {editing ? <PropertyForm initial={prop} onSaved={() => { setEditing(false); p.reload() }} /> : (
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
              <Panel title="Details">
                <p className="money text-3xl mb-4">{inr(prop.price, prop.listing_type === 'rent')}</p>
                <dl className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-sm">
                  {[['Type', human(prop.property_type)], ['Listing', prop.listing_type === 'rent' ? 'For rent' : 'For sale'], ['Bedrooms', prop.bedrooms ?? '-'],
                    ['Bathrooms', prop.bathrooms ?? '-'], ['Area', prop.area_sqft ? `${prop.area_sqft} sq ft` : '-'], ['Furnishing', human(prop.furnishing)],
                    ['Availability', human(prop.availability)], ['Owner or contact', prop.contact_name ?? '-'], ['Contact number', prop.contact_phone ?? '-']].map(([k, v]) => (
                    <div key={String(k)}><dt className="text-xs text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>))}
                </dl>
                {prop.description && <p className="mt-6 text-sm">{prop.description}</p>}
                {!!prop.amenities.length && <p className="mt-4 text-sm"><span className="text-muted">Amenities: </span>{prop.amenities.join(', ')}</p>}
              </Panel>
              <Panel title="Documents" actions={<Link to={`/documents?property=${id}`} className="text-sm">Upload or ask</Link>}>
                <Region q={docs} empty={(d) => !d.length && <Empty title="No documents for this listing" />}>
                  {(list) => <ul className="text-sm space-y-2">{list.map((d) => <li key={d.id}>{d.filename} <span className="text-xs text-muted">{human(d.doc_type)}</span></li>)}</ul>}
                </Region>
              </Panel>
            </div>
          )}
        </>
      )}
    </Region>
  )
}

function PropertyForm({ initial, onSaved }: { initial?: Property; onSaved: () => void }) {
  const [error, setError] = useState<string | null>(null)
  const v = initial
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    const body: Record<string, unknown> = {}
    for (const [k, val] of Object.entries(f)) {
      if (['price', 'bedrooms', 'bathrooms', 'area_sqft'].includes(k)) body[k] = val ? Number(val) : null
      else if (k === 'amenities') body[k] = val.split(',').map((s) => s.trim()).filter(Boolean)
      else body[k] = val || null
    }
    try {
      await api(v ? `/properties/${v.id}` : '/properties', { method: v ? 'PATCH' : 'POST', body })
      onSaved()
    } catch (err) { setError((err as Error).message) }
  }
  return (
    <form onSubmit={submit} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <div className="sm:col-span-2"><Field label="Title"><input className="input" name="title" required defaultValue={v?.title} /></Field></div>
      <Field label="Locality"><input className="input" name="location" required defaultValue={v?.location} /></Field>
      <Field label="City"><input className="input" name="city" required defaultValue={v?.city ?? 'Bengaluru'} /></Field>
      <Field label="Type"><select className="input" name="property_type" defaultValue={v?.property_type ?? 'apartment'}>{TYPES.map((t) => <option key={t} value={t}>{human(t)}</option>)}</select></Field>
      <Field label="Listing"><select className="input" name="listing_type" defaultValue={v?.listing_type ?? 'sale'}><option value="sale">Sale</option><option value="rent">Rent</option></select></Field>
      <Field label="Price (₹, monthly for rent)"><input className="input" name="price" inputMode="numeric" required defaultValue={v?.price} /></Field>
      <Field label="Availability"><select className="input" name="availability" defaultValue={v?.availability ?? 'available'}>{['available', 'on_hold', 'sold', 'rented'].map((a) => <option key={a} value={a}>{human(a)}</option>)}</select></Field>
      <Field label="Bedrooms"><input className="input" name="bedrooms" type="number" min={0} max={10} defaultValue={v?.bedrooms ?? ''} /></Field>
      <Field label="Bathrooms"><input className="input" name="bathrooms" type="number" min={0} max={10} defaultValue={v?.bathrooms ?? ''} /></Field>
      <Field label="Area (sq ft)"><input className="input" name="area_sqft" inputMode="numeric" defaultValue={v?.area_sqft ?? ''} /></Field>
      <Field label="Furnishing"><select className="input" name="furnishing" defaultValue={v?.furnishing ?? ''}><option value="">Not stated</option><option value="unfurnished">Unfurnished</option><option value="semi_furnished">Semi furnished</option><option value="furnished">Furnished</option></select></Field>
      <div className="sm:col-span-2"><Field label="Amenities, comma separated"><input className="input" name="amenities" defaultValue={v?.amenities.join(', ')} /></Field></div>
      <Field label="Owner or contact"><input className="input" name="contact_name" defaultValue={v?.contact_name ?? ''} /></Field>
      <Field label="Contact number"><input className="input fig" name="contact_phone" inputMode="tel" defaultValue={v?.contact_phone ?? ''} /></Field>
      <div className="sm:col-span-2 lg:col-span-4"><Field label="Description"><textarea className="input min-h-[80px]" name="description" defaultValue={v?.description ?? ''} /></Field></div>
      {error && <div className="sm:col-span-2 lg:col-span-4"><Notice tone="error">{error}</Notice></div>}
      <div className="sm:col-span-2 lg:col-span-4"><button type="submit" className="btn btn--ink">{v ? 'Save listing' : 'Add listing'}</button></div>
    </form>
  )
}
