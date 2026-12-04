import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, auth, type User } from '../services/api'

interface AuthCtx { user: User | null; ready: boolean; signIn: (token: string, user: User) => void; signOut: () => void }
const Ctx = createContext<AuthCtx>({ user: null, ready: false, signIn: () => {}, signOut: () => {} })

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(!auth.get())
  useEffect(() => {
    if (!auth.get()) return
    api<User>('/auth/me').then(setUser).catch(() => auth.clear()).finally(() => setReady(true))
  }, [])
  const signIn = (token: string, u: User) => { auth.set(token); setUser(u) }
  const signOut = () => { auth.clear(); setUser(null) }
  return <Ctx.Provider value={{ user, ready, signIn, signOut }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)
