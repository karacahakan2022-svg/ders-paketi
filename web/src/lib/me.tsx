import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError } from './api'
import type { Me } from './types'

type Ctx = { me: Me | null; error: string; status: number; refresh: () => Promise<void>; set: (m: Me) => void }
const MeContext = createContext<Ctx>({ me: null, error: '', status: 0, refresh: async () => {}, set: () => {} })

export function MeProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [error, setError] = useState('')
  const [status, setStatus] = useState(0)

  const refresh = useCallback(async () => {
    try {
      setMe(await api.me())
      setError('')
      setStatus(200)
    } catch (e) {
      setError((e as Error).message)
      setStatus(e instanceof ApiError ? e.status : 0)
    }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  return <MeContext.Provider value={{ me, error, status, refresh, set: setMe }}>{children}</MeContext.Provider>
}

export const useMe = () => useContext(MeContext)

/** Ders açmadan önce hesapta bulunması gerekenler. */
export function profileGaps(me: Me): string[] {
  const g: string[] = []
  if (!me.full_name?.trim()) g.push('ad soyad')
  if (!me.institution) g.push('üniversite')
  if (!me.faculty_id && !me.faculty.trim()) g.push('fakülte')
  if (!me.department_id && !me.department.trim()) g.push('bölüm')
  return g
}
