import { useEffect, useState, useCallback, useMemo } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useExceptions } from '@/api/queries'
import { MaterialityBadge } from '@/components/MaterialityBadge'
import { StatusBadge } from '@/components/StatusBadge'
import { formatCurrency, formatCompact, formatDate, EXCEPTION_LABELS } from '@/lib/utils'
import type {
  ExceptionListItem,
  ExceptionType,
  ExceptionSort,
  ExceptionStatus,
  Materiality,
  SourceSystem,
} from '@/types/api'
import { Search, Loader2, AlertTriangle, X, ChevronLeft, ChevronRight, SlidersHorizontal } from 'lucide-react'

// ─── Type badge ──────────────────────────────────────────────────────────────

function TypeBadge({ value }: { value: ExceptionType }) {
  const colors: Record<ExceptionType, string> = {
    PROCESSOR_FEE: 'bg-blue-100 text-blue-800',
    DUPLICATE: 'bg-spot-navy/10 text-spot-navy',
    MISSING_GL: 'bg-red-100 text-red-800',
    TIMING_DIFFERENCE: 'bg-amber-100 text-amber-800',
    AMBIGUOUS: 'bg-purple-100 text-purple-800',
    UNCLASSIFIED: 'bg-gray-100 text-gray-600',
  }
  return (
    <span className={`inline-flex items-center rounded px-1.5 py-0.5 text-xs font-medium ${colors[value] ?? colors.UNCLASSIFIED}`}>
      {EXCEPTION_LABELS[value] ?? value}
    </span>
  )
}

// ─── Exception row ────────────────────────────────────────────────────────────

function ExceptionRow({ item }: { item: ExceptionListItem }) {
  const navigate = useNavigate()
  return (
    <tr
      className="border-b border-gray-100 hover:bg-spot-cream/50 cursor-pointer transition-colors"
      onClick={() => navigate(`/spotlight/${item.id}`)}
    >
      <td className="px-4 py-3">
        <div className="text-sm font-medium text-spot-navy truncate max-w-[220px]" title={item.description ?? ''}>
          {item.description ?? '—'}
        </div>
        <div className="text-xs text-gray-400 mt-0.5">
          {item.source ?? '—'} · {formatDate(item.transaction_date)}
        </div>
      </td>
      <td className="px-4 py-3 font-mono text-xs text-gray-600">
        {item.reference ?? <span className="text-gray-300">—</span>}
      </td>
      <td className="px-4 py-3 text-right tabular-nums text-sm font-medium">
        {formatCurrency(item.total_exposure)}
      </td>
      <td className="px-4 py-3">
        <MaterialityBadge value={item.materiality} />
      </td>
      <td className="px-4 py-3">
        <TypeBadge value={item.preliminary_type} />
      </td>
      <td className="px-4 py-3">
        <StatusBadge value={item.status} />
      </td>
    </tr>
  )
}

// ─── Queue tab definitions ────────────────────────────────────────────────────

type QueueTab = 'priority' | 'needs_investigation' | 'ready' | 'requires_review' | 'escalated' | 'all'

interface TabDef {
  id: QueueTab
  label: string
  description: string
  filters: Record<string, string | boolean | undefined>
  sortDefault: ExceptionSort
}

const QUEUE_TABS: TabDef[] = [
  {
    id: 'priority',
    label: 'Priority',
    description: 'High materiality, escalated, and ready-to-review exceptions ordered by urgency',
    filters: { status: undefined, materiality: 'HIGH', sort: 'materiality_desc' },
    sortDefault: 'materiality_desc',
  },
  {
    id: 'needs_investigation',
    label: 'Needs Investigation',
    description: 'Active exceptions without a Spot AI investigation',
    filters: { investigated: false },
    sortDefault: 'exposure_desc',
  },
  {
    id: 'ready',
    label: 'Ready for Review',
    description: 'Spot is confident — awaiting accountant decision',
    filters: { status: 'READY_FOR_REVIEW' },
    sortDefault: 'exposure_desc',
  },
  {
    id: 'requires_review',
    label: 'Requires Review',
    description: 'Spot is uncertain — human judgment required',
    filters: { status: 'REQUIRES_REVIEW' },
    sortDefault: 'exposure_desc',
  },
  {
    id: 'escalated',
    label: 'Escalated',
    description: 'Exceptions flagged for further review',
    filters: { status: 'ESCALATED' },
    sortDefault: 'exposure_desc',
  },
  {
    id: 'all',
    label: 'All Active',
    description: 'All exceptions except resolved',
    filters: {},
    sortDefault: 'exposure_desc',
  },
]

// ─── Pagination ───────────────────────────────────────────────────────────────

const PAGE_SIZE = 25

function Pagination({
  page,
  total,
  pageSize,
  onPage,
}: {
  page: number
  total: number
  pageSize: number
  onPage: (p: number) => void
}) {
  const totalPages = Math.ceil(total / pageSize)
  if (totalPages <= 1) return null
  const start = (page - 1) * pageSize + 1
  const end = Math.min(page * pageSize, total)

  return (
    <div className="flex items-center justify-between px-4 py-3 border-t border-gray-100 bg-white">
      <span className="text-xs text-gray-500">
        Showing {start.toLocaleString()}–{end.toLocaleString()} of {total.toLocaleString()}
      </span>
      <div className="flex items-center gap-1">
        <button
          onClick={() => onPage(page - 1)}
          disabled={page <= 1}
          className="rounded p-1 text-gray-400 hover:text-spot-navy disabled:opacity-30"
        >
          <ChevronLeft size={16} />
        </button>
        {/* Page numbers — show up to 7 around current */}
        {Array.from({ length: totalPages }, (_, i) => i + 1)
          .filter((p) => p === 1 || p === totalPages || Math.abs(p - page) <= 2)
          .reduce<(number | 'gap')[]>((acc, p, i, arr) => {
            if (i > 0 && p - (arr[i - 1] as number) > 1) acc.push('gap')
            acc.push(p)
            return acc
          }, [])
          .map((p, i) =>
            p === 'gap' ? (
              <span key={`gap-${i}`} className="px-1 text-gray-300 text-xs">…</span>
            ) : (
              <button
                key={p}
                onClick={() => onPage(p)}
                className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  p === page
                    ? 'bg-spot-navy text-white'
                    : 'text-gray-600 hover:bg-gray-100'
                }`}
              >
                {p}
              </button>
            )
          )}
        <button
          onClick={() => onPage(page + 1)}
          disabled={page >= totalPages}
          className="rounded p-1 text-gray-400 hover:text-spot-navy disabled:opacity-30"
        >
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  )
}

// ─── Options ──────────────────────────────────────────────────────────────────

const SORT_OPTIONS: { value: ExceptionSort; label: string }[] = [
  { value: 'exposure_desc', label: 'Exposure: High → Low' },
  { value: 'exposure_asc', label: 'Exposure: Low → High' },
  { value: 'materiality_desc', label: 'Materiality: High → Low' },
  { value: 'date_desc', label: 'Date: Newest first' },
  { value: 'date_asc', label: 'Date: Oldest first' },
  { value: 'type', label: 'Exception Type' },
]

const EXCEPTION_TYPE_OPTIONS: { value: ExceptionType; label: string }[] = [
  { value: 'PROCESSOR_FEE', label: 'Processor Fee' },
  { value: 'DUPLICATE', label: 'Duplicate' },
  { value: 'MISSING_GL', label: 'Missing GL' },
  { value: 'TIMING_DIFFERENCE', label: 'Timing Difference' },
  { value: 'AMBIGUOUS', label: 'Ambiguous' },
  { value: 'UNCLASSIFIED', label: 'Unclassified' },
]

const SOURCE_OPTIONS: { value: SourceSystem; label: string }[] = [
  { value: 'GL', label: 'General Ledger' },
  { value: 'BANK', label: 'Bank Transactions' },
  { value: 'AP', label: 'AP / Payment Register' },
  { value: 'PROCESSOR', label: 'Processor Settlements' },
]

const STATUS_OPTIONS: { value: ExceptionStatus | ''; label: string }[] = [
  { value: '', label: 'All Statuses' },
  { value: 'NEW', label: 'New' },
  { value: 'INVESTIGATED', label: 'Investigated' },
  { value: 'READY_FOR_REVIEW', label: 'Ready for Review' },
  { value: 'REQUIRES_REVIEW', label: 'Requires Review' },
  { value: 'ESCALATED', label: 'Escalated' },
  { value: 'RESOLVED', label: 'Resolved' },
]

function parseInvestigated(val: string | null): boolean | undefined {
  if (val === 'true') return true
  if (val === 'false') return false
  return undefined
}

function parseTab(val: string | null): QueueTab {
  if (QUEUE_TABS.some((t) => t.id === val)) return val as QueueTab
  return 'priority'
}

// ─── Main component ───────────────────────────────────────────────────────────

export function Spotlight() {
  const [searchParams, setSearchParams] = useSearchParams()

  // Active queue tab
  const [activeTab, setActiveTab] = useState<QueueTab>(parseTab(searchParams.get('queue')))

  // Overlay filters (additional narrowing within the queue)
  const [search, setSearch] = useState(searchParams.get('search') ?? '')
  const [typeFilter, setTypeFilter] = useState<ExceptionType | ''>(
    (searchParams.get('type') as ExceptionType) ?? ''
  )
  const [statusFilter, setStatusFilter] = useState<ExceptionStatus | ''>(
    (searchParams.get('status') as ExceptionStatus) ?? ''
  )
  const [investigatedFilter, setInvestigatedFilter] = useState<boolean | undefined>(
    parseInvestigated(searchParams.get('investigated'))
  )
  const [materialityFilter, setMaterialityFilter] = useState<Materiality | ''>(
    (searchParams.get('materiality') as Materiality) ?? ''
  )
  const [sourceFilter, setSourceFilter] = useState<SourceSystem | ''>(
    (searchParams.get('source') as SourceSystem) ?? ''
  )
  const [sort, setSort] = useState<ExceptionSort>(
    (searchParams.get('sort') as ExceptionSort) ?? 'exposure_desc'
  )
  const [page, setPage] = useState(parseInt(searchParams.get('page') ?? '1', 10) || 1)
  const [showMoreFilters, setShowMoreFilters] = useState(false)

  // When URL params arrive from Dashboard deep-links, check whether we should
  // set a specific tab (e.g. ?status=READY_FOR_REVIEW → 'ready' tab)
  useEffect(() => {
    const urlStatus = searchParams.get('status') as ExceptionStatus | null
    const urlInvestigated = searchParams.get('investigated')
    const urlQueue = searchParams.get('queue')

    if (urlQueue) {
      setActiveTab(parseTab(urlQueue))
      return
    }

    // Map deep-link status params to tab (preserving the status filter too)
    if (urlStatus === 'READY_FOR_REVIEW') setActiveTab('ready')
    else if (urlStatus === 'REQUIRES_REVIEW') setActiveTab('requires_review')
    else if (urlStatus === 'ESCALATED') setActiveTab('escalated')
    else if (urlInvestigated === 'false') setActiveTab('needs_investigation')
    else if (urlInvestigated === 'true') setActiveTab('all')
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Determine whether the current tab drives built-in filters
  const tabDef = QUEUE_TABS.find((t) => t.id === activeTab)!

  // Build combined filters: tab defaults + user overlays
  // User overlays take precedence — this allows the user to narrow further within a tab
  const filters = useMemo(() => {
    const f: Record<string, string | boolean | number | undefined> = {}

    // Apply tab's built-in filters
    if (tabDef.filters.status) f.status = tabDef.filters.status as string
    if (tabDef.filters.materiality) f.materiality = tabDef.filters.materiality as string
    if (tabDef.filters.investigated !== undefined) f.investigated = tabDef.filters.investigated as boolean

    // Apply user overlay filters (overrides tab defaults)
    if (statusFilter) f.status = statusFilter
    if (materialityFilter) f.materiality = materialityFilter
    if (typeFilter) f.type = typeFilter
    if (sourceFilter) f.source = sourceFilter
    if (investigatedFilter !== undefined) f.investigated = investigatedFilter
    if (search) f.search = search

    // Sort
    f.sort = sort

    // Pagination — always fetch page 1 without page_size limit for total calculation
    // We fetch page_size=5000 to get all results, then slice in-component for pagination.
    // This avoids a double-fetch for the total count while keeping the backend simple.
    f.page_size = 5000

    return f
  }, [tabDef, statusFilter, materialityFilter, typeFilter, sourceFilter, investigatedFilter, search, sort])

  const { data: allExceptions, isLoading, error } = useExceptions(filters)

  // Priority queue sort: apply deterministic priority order in the client
  // 1. HIGH materiality → MEDIUM → LOW
  // 2. Within materiality: ESCALATED/REQUIRES_REVIEW → READY_FOR_REVIEW → NEW → others
  // 3. By exposure desc
  const displayExceptions = useMemo(() => {
    if (!allExceptions) return []
    if (activeTab !== 'priority') return allExceptions

    const matOrder = { HIGH: 0, MEDIUM: 1, LOW: 2 }
    const statusOrder: Record<string, number> = {
      ESCALATED: 0,
      REQUIRES_REVIEW: 1,
      READY_FOR_REVIEW: 2,
      NEW: 3,
      INVESTIGATED: 4,
      RESOLVED: 99,
    }

    return [...allExceptions].sort((a, b) => {
      const matDiff = (matOrder[a.materiality] ?? 2) - (matOrder[b.materiality] ?? 2)
      if (matDiff !== 0) return matDiff
      const statusDiff = (statusOrder[a.status] ?? 5) - (statusOrder[b.status] ?? 5)
      if (statusDiff !== 0) return statusDiff
      return parseFloat(String(b.total_exposure)) - parseFloat(String(a.total_exposure))
    })
  }, [allExceptions, activeTab])

  const total = displayExceptions.length
  const pageItems = displayExceptions.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  // Sync filters to URL
  const syncUrl = useCallback(() => {
    const params: Record<string, string> = {}
    if (activeTab !== 'priority') params.queue = activeTab
    if (search) params.search = search
    if (typeFilter) params.type = typeFilter
    if (statusFilter) params.status = statusFilter
    if (investigatedFilter !== undefined) params.investigated = String(investigatedFilter)
    if (materialityFilter) params.materiality = materialityFilter
    if (sourceFilter) params.source = sourceFilter
    if (sort !== tabDef.sortDefault) params.sort = sort
    if (page > 1) params.page = String(page)
    setSearchParams(params, { replace: true })
  }, [activeTab, search, typeFilter, statusFilter, investigatedFilter, materialityFilter, sourceFilter, sort, page, tabDef, setSearchParams])

  useEffect(() => { syncUrl() }, [syncUrl])

  const hasOverlayFilters = !!(typeFilter || statusFilter || investigatedFilter !== undefined || materialityFilter || sourceFilter || search)

  const clearOverlayFilters = () => {
    setSearch('')
    setTypeFilter('')
    setStatusFilter('')
    setInvestigatedFilter(undefined)
    setMaterialityFilter('')
    setSourceFilter('')
    setSort(tabDef.sortDefault)
    setPage(1)
  }

  const handleTabChange = (tab: QueueTab) => {
    setActiveTab(tab)
    clearOverlayFilters()
  }

  const totalExposure = displayExceptions.reduce(
    (s, e) => s + parseFloat(String(e.total_exposure)), 0
  )

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-5">
        <h1 className="text-2xl font-semibold text-spot-navy">Spotlight</h1>
        <p className="text-sm text-gray-500 mt-1">Exception work queue — {tabDef.description}</p>
      </div>

      {/* Queue tabs */}
      <div className="flex flex-wrap gap-1 mb-5 border-b border-gray-200 pb-0">
        {QUEUE_TABS.map((tab) => (
          <button
            key={tab.id}
            onClick={() => handleTabChange(tab.id)}
            className={`px-4 py-2 text-sm font-medium rounded-t-md transition-colors border border-b-0 -mb-px ${
              activeTab === tab.id
                ? 'bg-white border-gray-200 text-spot-navy'
                : 'bg-transparent border-transparent text-gray-500 hover:text-spot-navy hover:border-gray-100'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Primary filter bar */}
      <div className="flex flex-wrap items-center gap-3 mb-4">
        {/* Search */}
        <div className="relative min-w-[200px] flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={14} />
          <input
            type="text"
            placeholder="Search description, reference, entity..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1) }}
            className="w-full rounded-md border border-spot-slate/60 bg-white pl-9 pr-3 py-2 text-sm text-gray-700 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          />
        </div>

        {/* Sort */}
        <select
          value={sort}
          onChange={(e) => { setSort(e.target.value as ExceptionSort); setPage(1) }}
          className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
        >
          {SORT_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>

        {/* More filters toggle */}
        <button
          onClick={() => setShowMoreFilters((v) => !v)}
          className={`flex items-center gap-1.5 rounded-md border px-3 py-2 text-sm transition-colors ${
            showMoreFilters || hasOverlayFilters
              ? 'border-spot-blue bg-spot-blue/5 text-spot-navy'
              : 'border-spot-slate/60 bg-white text-gray-600 hover:border-spot-blue/50'
          }`}
        >
          <SlidersHorizontal size={13} />
          Filters {hasOverlayFilters ? '(active)' : ''}
        </button>

        {/* Clear */}
        {hasOverlayFilters && (
          <button onClick={clearOverlayFilters} className="flex items-center gap-1 text-xs text-gray-500 hover:text-spot-navy">
            <X size={12} /> Clear
          </button>
        )}

        {/* Count + Exposure summary */}
        {allExceptions && !isLoading && (
          <div className="ml-auto text-right">
            <span className="text-sm text-gray-700 font-medium">{total.toLocaleString()} exception{total !== 1 ? 's' : ''}</span>
            {total > 0 && (
              <span className="text-xs text-gray-400 ml-2">· {formatCompact(totalExposure)} exposure</span>
            )}
          </div>
        )}
      </div>

      {/* More filters panel */}
      {showMoreFilters && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-spot-slate/40 bg-gray-50 px-4 py-3">
          {/* Investigated filter */}
          <select
            value={investigatedFilter === undefined ? '' : String(investigatedFilter)}
            onChange={(e) => {
              const v = e.target.value
              setInvestigatedFilter(v === '' ? undefined : v === 'true')
              setPage(1)
            }}
            className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          >
            <option value="">All (Investigated + New)</option>
            <option value="true">Investigated by Spot</option>
            <option value="false">Not yet investigated</option>
          </select>

          {/* Status filter */}
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value as ExceptionStatus | ''); setPage(1) }}
            className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>

          {/* Exception type filter */}
          <select
            value={typeFilter}
            onChange={(e) => { setTypeFilter(e.target.value as ExceptionType | ''); setPage(1) }}
            className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          >
            <option value="">All Types</option>
            {EXCEPTION_TYPE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>

          {/* Materiality filter */}
          <select
            value={materialityFilter}
            onChange={(e) => { setMaterialityFilter(e.target.value as Materiality | ''); setPage(1) }}
            className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          >
            <option value="">All Materiality</option>
            <option value="HIGH">High</option>
            <option value="MEDIUM">Medium</option>
            <option value="LOW">Low</option>
          </select>

          {/* Source filter */}
          <select
            value={sourceFilter}
            onChange={(e) => { setSourceFilter(e.target.value as SourceSystem | ''); setPage(1) }}
            className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          >
            <option value="">All Sources</option>
            {SOURCE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        </div>
      )}

      {/* Priority queue definition note */}
      {activeTab === 'priority' && !hasOverlayFilters && (
        <div className="mb-4 rounded-md border border-gray-100 bg-gray-50 px-4 py-2.5 text-xs text-gray-500">
          <strong>Priority order:</strong> HIGH materiality → Escalated/Requires Review → Ready for Review → larger exposures.
          Deterministic only — no AI confidence score used for unexamined exceptions.
        </div>
      )}

      {/* Table */}
      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="animate-spin text-spot-blue" size={28} />
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
          <AlertTriangle className="mx-auto mb-2 text-red-500" size={20} />
          <p className="text-sm text-red-700">Failed to load exceptions. Is the backend running?</p>
        </div>
      ) : pageItems.length === 0 ? (
        <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
          <p className="text-gray-500">
            {hasOverlayFilters
              ? 'No exceptions match your filters.'
              : activeTab === 'priority'
              ? 'No high-priority exceptions. The close is in good shape.'
              : `No exceptions in the ${tabDef.label} queue.`}
          </p>
          {hasOverlayFilters && (
            <button onClick={clearOverlayFilters} className="mt-2 text-sm text-spot-blue hover:underline">
              Clear filters
            </button>
          )}
        </div>
      ) : (
        <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 bg-gray-50">
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Transaction / Entity</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Reference</th>
                <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">Exposure</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Materiality</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Issue</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Workflow</th>
              </tr>
            </thead>
            <tbody>
              {pageItems.map((item) => (
                <ExceptionRow key={item.id} item={item} />
              ))}
            </tbody>
          </table>
          <Pagination
            page={page}
            total={total}
            pageSize={PAGE_SIZE}
            onPage={(p) => { setPage(p); window.scrollTo(0, 0) }}
          />
        </div>
      )}
    </div>
  )
}
