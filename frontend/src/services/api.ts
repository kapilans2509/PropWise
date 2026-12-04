// Thin client over the PropWise REST API. The token lives in localStorage; a 401 sends the user back to sign in.

export type Role = 'admin' | 'broker'
export interface User { id: number; name: string; email: string; role: Role; phone: string | null; is_active: boolean }
export type LeadStatus = 'new' | 'qualified' | 'high_intent' | 'follow_up' | 'not_suitable' | 'converted' | 'lost'
export interface Lead {
  id: number; name: string | null; phone: string | null; email: string | null; source: string; status: LeadStatus
  qualification_reasons: string[]; location: string | null; city: string | null; property_type: string | null
  bedrooms: number | null; budget_min: number | null; budget_max: number | null; intent: 'buy' | 'rent' | null
  amenities: string[]; timeline: string | null; additional_requirements: string | null; assigned_to_id: number | null
  is_demo: boolean; created_at: string; updated_at: string; first_response_at: string | null; converted_at: string | null
  notes?: { id: number; body: string; author_id: number | null; created_at: string }[]
}
export interface Property {
  id: number; code: string; title: string; description: string | null; location: string; city: string; property_type: string
  listing_type: 'sale' | 'rent'; price: number; bedrooms: number | null; bathrooms: number | null; area_sqft: number | null
  amenities: string[]; furnishing: string | null; availability: string; images: string[]; contact_name: string | null
  contact_phone: string | null; is_demo: boolean; created_at: string
}
export interface Message { id: number; direction: 'in' | 'out'; msg_type: string; body: string; status: string; simulated: boolean; error: string | null; created_at: string }
export interface Conversation { id: number; lead_id: number; lead_name: string | null; lead_phone: string | null; lead_status: string | null; last_message_at: string | null; last_message: string | null; pending_approvals: number }
export interface Match { property_id: number; code: string; title: string; location: string; city?: string; price: number; listing_type: string; bedrooms?: number | null; availability?: string; score: number; reasons: string[] }
export interface Approval {
  id: number; lead_id: number; kind: string; draft: string; final_text: string | null; status: string; error: string | null
  decided_at: string | null; created_at: string; lead_name: string | null; lead_phone: string | null
  context: { customer_message?: string; matches?: Match[]; qualification?: { status: string; reasons: string[]; missing_fields: string[] }; unsupported_type?: string; trace_id?: string }
}
export interface FollowUp { id: number; lead_id: number; due_at: string; note: string | null; status: string; completed_at: string | null; lead_name: string | null }
export interface SiteVisit { id: number; lead_id: number; property_id: number; scheduled_at: string; status: string; calendar_provider: string; notes: string | null; lead_name: string | null; property_title: string | null }
export interface Doc { id: number; property_id: number | null; filename: string; content_type: string; size_bytes: number; doc_type: string; extracted: Record<string, unknown>; created_at: string }
export interface DocAnswer { answer: string; answered: boolean; citations: { document_id: number; filename: string; page: number; excerpt: string }[]; missing: string[]; provider: string }
export interface Integrations { mode: 'live' | 'simulation'; llm_provider: string; calendar: string; webhook_verify_token_set: boolean; app_secret_set: boolean; phone_number_id_set: boolean }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

const TOKEN = 'propwise.token'
export const auth = {
  get: () => localStorage.getItem(TOKEN),
  set: (t: string) => localStorage.setItem(TOKEN, t),
  clear: () => localStorage.removeItem(TOKEN),
}

export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = auth.get()
  if (token) headers.Authorization = `Bearer ${token}`
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  let res: Response
  try {
    res = await fetch(`/api${path}`, { method: opts.method ?? (opts.body || opts.form ? 'POST' : 'GET'), headers,
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined) })
  } catch {
    throw new ApiError(0, 'Cannot reach the PropWise server. Is the backend running?')
  }
  if (res.status === 401 && token) {
    auth.clear()
    window.location.assign('/login')
  }
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const d = data?.detail
    const msg = Array.isArray(d) ? d.map((e: { loc: string[]; msg: string }) => `${e.loc.slice(1).join('.')}: ${e.msg}`).join('; ') : d
    throw new ApiError(res.status, msg || `Request failed (${res.status})`)
  }
  return data as T
}

export const qs = (params: Record<string, string | number | null | undefined>) => {
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v !== null && v !== undefined && v !== '') p.set(k, String(v)) })
  const s = p.toString()
  return s ? `?${s}` : ''
}
