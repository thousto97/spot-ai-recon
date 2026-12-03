import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import type {
  RunSummary,
  ExceptionListItem,
  ExceptionDetail,
  EvidenceBundle,
  ExceptionAnalytics,
  ExceptionFilters,
  IngestionSource,
  InvestigationResult,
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
      void qc.invalidateQueries({ queryKey: ['analytics'] })
    },
  })
}

// ---- Exceptions (Spotlight) ----

export function useExceptions(filters?: ExceptionFilters) {
  const params = new URLSearchParams()
  if (filters?.type) params.set('type', filters.type)
  if (filters?.status) params.set('status', filters.status)
  if (filters?.materiality) params.set('materiality', filters.materiality)
  if (filters?.source) params.set('source', filters.source)
  if (filters?.search) params.set('search', filters.search)
  if (filters?.start_date) params.set('start_date', filters.start_date)
  if (filters?.end_date) params.set('end_date', filters.end_date)
  if (filters?.min_exposure) params.set('min_exposure', filters.min_exposure)
  if (filters?.max_exposure) params.set('max_exposure', filters.max_exposure)
  if (filters?.sort) params.set('sort', filters.sort)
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

export function useEvidenceBundle(id: string) {
  return useQuery<EvidenceBundle>({
    queryKey: ['evidence', id],
    queryFn: () => fetchJson(`${BASE}/exceptions/${id}/evidence`),
    enabled: !!id,
  })
}

// ---- Investigation ----

export function useInvestigate(exceptionId: string) {
  const qc = useQueryClient()
  return useMutation<InvestigationResult, Error, { force?: boolean } | undefined>({
    mutationFn: (vars) => {
      const qs = vars?.force ? '?force=true' : ''
      return postJson(`${BASE}/exceptions/${exceptionId}/investigate${qs}`)
    },
    onSuccess: () => {
      // Refresh the exception detail (which now includes investigation) and status badge in list
      void qc.invalidateQueries({ queryKey: ['exception', exceptionId] })
      void qc.invalidateQueries({ queryKey: ['exceptions'] })
    },
  })
}

// ---- Analytics ----

export function useExceptionAnalytics() {
  return useQuery<ExceptionAnalytics>({
    queryKey: ['analytics', 'exceptions'],
    queryFn: () => fetchJson(`${BASE}/analytics/exceptions`),
    retry: false,
  })
}

// ---- Data sources ----

export function useSources() {
  return useQuery<IngestionSource[]>({
    queryKey: ['sources'],
    queryFn: () => fetchJson(`${BASE}/data/sources`),
  })
}
