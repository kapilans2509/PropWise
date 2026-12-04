import { useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { Field, Notice } from '../components/ui'
import { useAuth } from '../hooks/useAuth'
import { api, type User } from '../services/api'

export default function Login() {
  const { user, signIn } = useAuth()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/" replace />

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    setBusy(true)
    setError(null)
    try {
      const r = await api<{ access_token: string; user: User }>(`/auth/${mode}`, { body: f })
      signIn(r.access_token, r.user)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="min-h-dvh grid lg:grid-cols-2">
      <section className="hidden lg:flex flex-col justify-between bg-board text-board-type p-12">
        <div className="flex items-center gap-2"><img src="/favicon.svg" width="28" height="28" alt="" className="invert" /><span className="text-xl font-semibold">PropWise</span></div>
        <div>
          <h1 className="text-[2.6rem] leading-[1.05] max-w-[14ch]">Every enquiry answered, with you signing off.</h1>
          <p className="mt-4 max-w-[44ch] text-board-type/80">WhatsApp leads are read, qualified and matched to your inventory. You approve every reply before it goes out.</p>
        </div>
        <p className="text-sm text-board-type/60">For brokers in Bengaluru, Chennai and beyond.</p>
      </section>
      <section className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-[22rem] space-y-4" noValidate>
          <h2 className="text-xl">{mode === 'login' ? 'Sign in' : 'Set up your agency'}</h2>
          {mode === 'register' && <Field label="Your name"><input className="input" name="name" autoComplete="name" required /></Field>}
          <Field label="Email"><input className="input" name="email" type="email" autoComplete="email" required /></Field>
          <Field label="Password" hint={mode === 'register' ? 'At least 8 characters' : undefined}>
            <input className="input" name="password" type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} required minLength={8} />
          </Field>
          {error && <Notice tone="error">{error}</Notice>}
          <button type="submit" className="btn btn--ink w-full justify-center" disabled={busy}>{busy ? 'Please wait' : mode === 'login' ? 'Sign in' : 'Create admin account'}</button>
          <button type="button" className="btn btn--quiet w-full justify-center" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
            {mode === 'login' ? 'First time here? Set up the agency' : 'I already have an account'}
          </button>
        </form>
      </section>
    </main>
  )
}
