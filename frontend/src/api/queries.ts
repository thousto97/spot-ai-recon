import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import type {
  RunSummary,
  ExceptionListItem,
  ExceptionDetail,
  IngestionSource,
  Materiality,
  ExceptionStatus,
} from '@/types/api'

const BASE = '/api/v1'

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`API error ${res.status}: ${url}`)
  return res.json() as Promise<T>
}

async function postJson<T>(url: string): Promise<T> {
  const res = await fetch(url, { method: 'POST' })
  if (!res.ok) throw new Error(`API error ${res.status}: ${url}`)
  return res.json() as Promise<T>
}

// ---- Runs ----

export function useLatestRun() {
  return useQuery<RunSummary>({
    queryKey: ['runs', 'latest'],
    queryFn: () => fetchJson(`${BASE}/runs/latest`),
    retry: false,
  })
}

export function useTriggerRun() {
  const qc = useQueryClient()
  return useMutation<RunSummary, Error>({
    mutationFn: () => postJson(`${BASE}/runs?period=2026-11`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['runs'] })
      void qc.invalidateQueries({ queryKey: ['exceptions'] })
      void qc.invalidateQueries({ queryKey: ['sources'] })
    },
  })
}

// ---- Exceptions (Spotlight) ----

export function useExceptions(filters?: { status?: ExceptionStatus; materiality?: Materiality }) {
  const params = new URLSearchParams()
  if (filters?.status) params.set('status', filters.status)
  if (filters?.materiality) params.set('materiality', filters.materiality)
  const qs = params.toString() ? `?${params.toString()}` : ''

  return useQuery<ExceptionListItem[]>({
    queryKey: ['exceptions', filters],
    queryFn: () => fetchJson(`${BASE}/exceptions${qs}`),
  })
}

export function useException(id: string) {
  return useQuery<ExceptionDetail>({
    queryKey: ['exception', id],
    queryFn: () => fetchJson(`${BASE}/exceptions/${id}`),
    enabled: !!id,
  })
}

// ---- Data sources ----

export function useSources() {
  return useQuery<IngestionSource[]>({
    queryKey: ['sources'],
    queryFn: () => fetchJson(`${BASE}/data/sources`),
  })
}
