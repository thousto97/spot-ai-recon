import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useExceptions } from '@/api/queries'
import { MaterialityBadge } from '@/components/MaterialityBadge'
import { StatusBadge } from '@/components/StatusBadge'
import { formatCurrency, formatDate, SOURCE_LABELS, EXCEPTION_LABELS } from '@/lib/utils'
import type { ExceptionListItem, Materiality } from '@/types/api'
import { Search, Loader2, AlertTriangle } from 'lucide-react'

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
      <td className="px-4 py-3 text-sm text-gray-600">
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
      <td className="px-4 py-3 text-xs text-gray-500">
        {EXCEPTION_LABELS[item.preliminary_type] ?? item.preliminary_type}
      </td>
    </tr>
  )
}

export function Spotlight() {
  const [materialityFilter, setMaterialityFilter] = useState<Materiality | ''>('')
  const [search, setSearch] = useState('')

  const { data: exceptions, isLoading, error } = useExceptions(
    materialityFilter ? { materiality: materialityFilter } : undefined
  )

  const filtered = exceptions?.filter((e) => {
    if (!search) return true
    const q = search.toLowerCase()
    return (
      e.description?.toLowerCase().includes(q) ||
      e.reference?.toLowerCase().includes(q) ||
      e.id.toLowerCase().includes(q)
    )
  })

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-spot-navy">Spotlight</h1>
        <p className="text-sm text-gray-500 mt-1">Exceptions requiring your attention</p>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-3 mb-5">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={14} />
          <input
            type="text"
            placeholder="Search exceptions..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-md border border-spot-slate/60 bg-white pl-9 pr-3 py-2 text-sm text-gray-700 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          />
        </div>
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
        {exceptions && (
          <span className="text-sm text-gray-500">
            {filtered?.length ?? 0} of {exceptions.length} exceptions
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
      ) : !filtered || filtered.length === 0 ? (
        <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
          <p className="text-gray-500">No exceptions found.</p>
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
              {filtered.map((item) => (
                <ExceptionRow key={item.id} item={item} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
