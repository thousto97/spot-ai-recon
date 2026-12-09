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
  HumanResolution,
  AuditLogEntry,
  ResolveRequest,
  DataReadiness,
  AccountOption,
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
      void qc.invalidateQueries({ queryKey: ['audit'] })
      void qc.invalidateQueries({ queryKey: ['data-status'] })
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
  if (filters?.investigated !== undefined) params.set('investigated', String(filters.investigated))
  if (filters?.search) params.set('search', filters.search)
  if (filters?.start_date) params.set('start_date', filters.start_date)
  if (filters?.end_date) params.set('end_date', filters.end_date)
  if (filters?.min_exposure) params.set('min_exposure', filters.min_exposure)
  if (filters?.max_exposure) params.set('max_exposure', filters.max_exposure)
  if (filters?.sort) params.set('sort', filters.sort)
  if (filters?.page !== undefined) params.set('page', String(filters.page))
  if (filters?.page_size !== undefined) params.set('page_size', String(filters.page_size))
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

// ---- Resolution ----

export function useResolve(exceptionId: string) {
  const qc = useQueryClient()
  return useMutation<HumanResolution, Error, ResolveRequest>({
    mutationFn: (body) =>
      fetch(`/api/v1/exceptions/${exceptionId}/resolve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }).then(async (res) => {
        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: 'Unknown error' }))
          throw new Error(
            typeof err.detail === 'string'
              ? err.detail
              : JSON.stringify(err.detail)
          )
        }
        return res.json()
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['exception', exceptionId] })
      void qc.invalidateQueries({ queryKey: ['exceptions'] })
      void qc.invalidateQueries({ queryKey: ['analytics'] })
      void qc.invalidateQueries({ queryKey: ['resolutions'] })
      void qc.invalidateQueries({ queryKey: ['audit'] })
    },
  })
}

export function useResolutions() {
  return useQuery<HumanResolution[]>({
    queryKey: ['resolutions'],
    queryFn: () => fetchJson('/api/v1/resolutions'),
  })
}

// ---- Audit Trail ----

export function useAuditTrail(params?: {
  actor?: string
  event_type?: string
  exception_id?: string
  scope?: string
  search?: string
  page?: number
  page_size?: number
}) {
  const qs = new URLSearchParams()
  if (params?.actor) qs.set('actor', params.actor)
  if (params?.event_type) qs.set('event_type', params.event_type)
  if (params?.exception_id) qs.set('exception_id', params.exception_id)
  if (params?.scope) qs.set('scope', params.scope)
  if (params?.search) qs.set('search', params.search)
  if (params?.page !== undefined) qs.set('page', String(params.page))
  if (params?.page_size !== undefined) qs.set('page_size', String(params.page_size))
  const query = qs.toString() ? `?${qs.toString()}` : ''
  return useQuery<AuditLogEntry[]>({
    queryKey: ['audit', params],
    queryFn: () => fetchJson(`/api/v1/audit${query}`),
  })
}

export function useExceptionAuditTrail(exceptionId: string) {
  return useQuery<AuditLogEntry[]>({
    queryKey: ['audit', 'exception', exceptionId],
    queryFn: () => fetchJson(`/api/v1/audit/exception/${exceptionId}`),
    enabled: !!exceptionId,
  })
}

// ---- Data sources ----

export function useSources() {
  return useQuery<IngestionSource[]>({
    queryKey: ['sources'],
    queryFn: () => fetchJson(`${BASE}/data/sources`),
  })
}

export function useDataStatus(period = '2026-11') {
  return useQuery<DataReadiness>({
    queryKey: ['data-status', period],
    queryFn: () => fetchJson(`${BASE}/data/status?period=${period}`),
    retry: false,
    staleTime: 30_000,
  })
}

// ---- Accounts ----

export function useAccounts() {
  return useQuery<AccountOption[]>({
    queryKey: ['accounts'],
    queryFn: () => fetchJson(`${BASE}/data/accounts`),
    staleTime: 5 * 60_000, // account codes rarely change during a session
  })
}
