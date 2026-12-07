import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import type { Catalog, Opp, Source } from './data'

type State = {
  opportunities: Opp[]; sources: Source[]; byId: Map<string, Opp>; refreshed?: string; updatedAt?: string
  loading: boolean; error: boolean; retry: () => void
  saved: Record<string, true>; toggleSaved: (id: string) => void
  grade: number; setGrade: (grade: number) => void
}
const Context = createContext<State | null>(null)

function load<T>(key: string, fallback: T): T {
  try { return JSON.parse(localStorage.getItem(key) ?? 'null') ?? fallback } catch { return fallback }
}
function migrateSaved(): Record<string, true> {
  const saved = load<Record<string, unknown>>('access.saved.v2', {})
  if (Object.keys(saved).length) return saved as Record<string, true>
  return Object.fromEntries(Object.keys(load<Record<string, unknown>>('access.saved.v1', {})).map(id => [id, true]))
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [catalog, setCatalog] = useState<Catalog>({ opportunities: [], sources: [] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [saved, setSaved] = useState(migrateSaved)
  const [grade, setGrade] = useState<number>(() => load('access.grade', load<{ grade?: number }>('access.preferences.v2', {}).grade ?? 0))

  useEffect(() => {
    try {
      localStorage.setItem('access.saved.v2', JSON.stringify(saved))
      localStorage.setItem('access.grade', JSON.stringify(grade))
    } catch { /* private mode: keep state in memory */ }
  }, [saved, grade])

  useEffect(() => {
    const request = new AbortController()
    setLoading(true)
    fetch(import.meta.env.BASE_URL + 'catalog.json', { signal: request.signal, cache: 'no-cache' })
      .then(response => { if (!response.ok) throw Error(String(response.status)); return response.json() })
      .then((data: Catalog) => {
        if (!Array.isArray(data.opportunities) || !Array.isArray(data.sources)) throw Error('invalid catalog')
        setCatalog(data)
        setError(false)
      })
      .catch(() => { if (!request.signal.aborted) setError(true) })
      .finally(() => { if (!request.signal.aborted) setLoading(false) })
    return () => request.abort()
  }, [attempt])

  const toggleSaved = useCallback((id: string) => setSaved(items => {
    const next = { ...items }
    if (next[id]) delete next[id]
    else next[id] = true
    return next
  }), [])
  const byId = useMemo(() => new Map(catalog.opportunities.map(o => [o.id, o])), [catalog])
  const value: State = { ...catalog, byId, loading, error, retry: () => setAttempt(n => n + 1), saved, toggleSaved, grade, setGrade }
  return <Context.Provider value={value}>{children}</Context.Provider>
}

export function useApp() {
  const state = useContext(Context)
  if (!state) throw Error('useApp outside AppProvider')
  return state
}
