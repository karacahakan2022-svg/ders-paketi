import type { Session } from '@supabase/supabase-js'
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { arrivedToSetPassword, supabase } from './supabase'

type Ctx = { session: Session | null; ready: boolean; mustSetPassword: boolean; passwordSet: () => void }
const SessionContext = createContext<Ctx>({ session: null, ready: false, mustSetPassword: false, passwordSet: () => {} })

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const [ready, setReady] = useState(false)
  const [mustSetPassword, setMust] = useState(arrivedToSetPassword)

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session)
      setReady(true)
    })
    const { data } = supabase.auth.onAuthStateChange((event, s) => {
      setSession(s)
      if (event === 'PASSWORD_RECOVERY') setMust(true)
    })
    return () => data.subscription.unsubscribe()
  }, [])

  return (
    <SessionContext.Provider value={{ session, ready, mustSetPassword, passwordSet: () => setMust(false) }}>
      {children}
    </SessionContext.Provider>
  )
}

export const useSession = () => useContext(SessionContext)
