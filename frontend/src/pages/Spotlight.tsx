import { useEffect, useState, useCallback } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useExceptions } from '@/api/queries'
import { MaterialityBadge } from '@/components/MaterialityBadge'
import { StatusBadge } from '@/components/StatusBadge'
import { formatCurrency, formatDate, SOURCE_LABELS, EXCEPTION_LABELS } from '@/lib/utils'
import type {
  ExceptionListItem,
  ExceptionType,
  ExceptionSort,
  Materiality,
  SourceSystem,
} from '@/types/api'
import { Search, Loader2, AlertTriangle, ChevronUp, ChevronDown, X } from 'lucide-react'

// Exception-type badge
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

function ExceptionRow({ item }: { item: ExceptionListItem }) {
  const navigate = useNavigate()
  return (
    <tr
      className="border-b border-gray-100 hover:bg-spot-cream/50 cursor-pointer transition-colors"
      onClick={() => navigate(`/spotlight/${item.id}`)}
    >
      <td className="px-4 py-3">
        <div className="text-sm font-medium text-spot-navy truncate max-w-xs">
          {item.description ?? '—'}
        </div>
        <div className="text-xs text-gray-400 mt-0.5">
          {item.source ? SOURCE_LABELS[item.source] : '—'} · {formatDate(item.transaction_date)}
        </div>
      </td>
      <td className="px-4 py-3 text-sm text-gray-600 font-mono text-xs">
        {item.reference ?? <span className="text-gray-300">—</span>}
      </td>
      <td className="px-4 py-3 text-sm font-medium text-right tabular-nums">
        {formatCurrency(item.total_exposure)}
      </td>
      <td className="px-4 py-3">
        <MaterialityBadge value={item.materiality} />
      </td>
      <td className="px-4 py-3">
        <StatusBadge value={item.status} />
      </td>
      <td className="px-4 py-3">
        <TypeBadge value={item.preliminary_type} />
      </td>
    </tr>
  )
}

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

export function Spotlight() {
  const [searchParams, setSearchParams] = useSearchParams()

  // Read initial state from URL params
  const [search, setSearch] = useState(searchParams.get('search') ?? '')
  const [typeFilter, setTypeFilter] = useState<ExceptionType | ''>(
    (searchParams.get('type') as ExceptionType) ?? ''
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

  // Sync filters to URL params
  const syncUrl = useCallback(() => {
    const params: Record<string, string> = {}
    if (search) params.search = search
    if (typeFilter) params.type = typeFilter
    if (materialityFilter) params.materiality = materialityFilter
    if (sourceFilter) params.source = sourceFilter
    if (sort !== 'exposure_desc') params.sort = sort
    setSearchParams(params, { replace: true })
  }, [search, typeFilter, materialityFilter, sourceFilter, sort, setSearchParams])

  useEffect(() => {
    syncUrl()
  }, [syncUrl])

  // Build filter object for API
  const filters = {
    ...(typeFilter ? { type: typeFilter } : {}),
    ...(materialityFilter ? { materiality: materialityFilter } : {}),
    ...(sourceFilter ? { source: sourceFilter } : {}),
    ...(search ? { search } : {}),
    sort,
  }

  const { data: exceptions, isLoading, error } = useExceptions(
    Object.keys(filters).length > 0 ? filters : { sort }
  )

  const hasFilters = !!(typeFilter || materialityFilter || sourceFilter || search)

  const clearFilters = () => {
    setSearch('')
    setTypeFilter('')
    setMaterialityFilter('')
    setSourceFilter('')
    setSort('exposure_desc')
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-spot-navy">Spotlight</h1>
        <p className="text-sm text-gray-500 mt-1">Exceptions requiring your attention</p>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 mb-5">
        {/* Search */}
        <div className="relative min-w-[200px] flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={14} />
          <input
            type="text"
            placeholder="Search description, reference, entity..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-md border border-spot-slate/60 bg-white pl-9 pr-3 py-2 text-sm text-gray-700 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          />
        </div>

        {/* Exception type filter */}
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value as ExceptionType | '')}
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
          onChange={(e) => setMaterialityFilter(e.target.value as Materiality | '')}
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
          onChange={(e) => setSourceFilter(e.target.value as SourceSystem | '')}
          className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
        >
          <option value="">All Sources</option>
          {SOURCE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>

        {/* Sort */}
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value as ExceptionSort)}
          className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
        >
          {SORT_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>

        {/* Clear filters */}
        {hasFilters && (
          <button
            onClick={clearFilters}
            className="flex items-center gap-1 text-xs text-gray-500 hover:text-spot-navy"
          >
            <X size={12} />
            Clear filters
          </button>
        )}

        {exceptions && (
          <span className="text-sm text-gray-500 ml-auto">
            {exceptions.length} exception{exceptions.length !== 1 ? 's' : ''}
          </span>
        )}
      </div>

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
      ) : !exceptions || exceptions.length === 0 ? (
        <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
          <p className="text-gray-500">No exceptions found matching your filters.</p>
          {hasFilters && (
            <button onClick={clearFilters} className="mt-2 text-sm text-spot-blue hover:underline">
              Clear filters
            </button>
          )}
        </div>
      ) : (
        <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 bg-gray-50">
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Transaction</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Reference</th>
                <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">Exposure</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Materiality</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Status</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Type</th>
              </tr>
            </thead>
            <tbody>
              {exceptions.map((item) => (
                <ExceptionRow key={item.id} item={item} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
