import { useParams, useNavigate } from 'react-router-dom'
import { useException } from '@/api/queries'
import { MaterialityBadge } from '@/components/MaterialityBadge'
import { StatusBadge } from '@/components/StatusBadge'
import { formatCurrency, formatDate, SOURCE_LABELS, EXCEPTION_LABELS } from '@/lib/utils'
import { ArrowLeft, Loader2, AlertTriangle } from 'lucide-react'

export function ExceptionDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { data: exc, isLoading, error } = useException(id ?? '')

  if (isLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2 className="animate-spin text-spot-blue" size={28} />
      </div>
    )
  }

  if (error || !exc) {
    return (
      <div className="p-8">
        <button onClick={() => navigate(-1)} className="flex items-center gap-1 text-sm text-gray-500 hover:text-spot-navy mb-4">
          <ArrowLeft size={14} /> Back to Spotlight
        </button>
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
          <AlertTriangle className="mx-auto mb-2 text-red-500" size={20} />
          <p className="text-sm text-red-700">Exception not found.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="p-8 max-w-4xl">
      {/* Back */}
      <button
        onClick={() => navigate(-1)}
        className="flex items-center gap-1 text-sm text-gray-500 hover:text-spot-navy mb-6"
      >
        <ArrowLeft size={14} /> Back to Spotlight
      </button>

      {/* Header */}
      <div className="flex items-start justify-between mb-6">
        <div>
          <h1 className="text-xl font-semibold text-spot-navy">Exception Detail</h1>
          <p className="text-xs text-gray-400 mt-1 font-mono">{exc.id}</p>
        </div>
        <div className="flex gap-2">
          <MaterialityBadge value={exc.materiality} />
          <StatusBadge value={exc.status} />
        </div>
      </div>

      {/* Summary card */}
      <div className="rounded-lg border border-gray-200 bg-white p-5 mb-6">
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <div>
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Exposure</p>
            <p className="text-lg font-semibold text-spot-navy">{formatCurrency(exc.total_exposure)}</p>
          </div>
          <div>
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Type</p>
            <p className="text-sm font-medium text-gray-800">{EXCEPTION_LABELS[exc.preliminary_type]}</p>
          </div>
          <div>
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Status</p>
            <StatusBadge value={exc.status} />
          </div>
          <div>
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Created</p>
            <p className="text-sm text-gray-600">{formatDate(exc.created_at)}</p>
          </div>
        </div>
      </div>

      {/* AI Investigation placeholder */}
      <div className="rounded-lg border border-spot-blue/30 bg-spot-blue/5 p-5 mb-6">
        <h2 className="text-sm font-semibold text-spot-navy mb-1">Spot's Finding</h2>
        <p className="text-sm text-gray-500">
          AI investigation is available in Phase 3. Select <strong>Investigate</strong> once Spot's AI
          engine is configured.
        </p>
      </div>

      {/* Source transactions */}
      <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
        <div className="border-b border-gray-200 px-5 py-3 bg-gray-50">
          <h2 className="text-sm font-semibold text-gray-700">
            Source Transactions ({exc.transactions.length})
          </h2>
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-100">
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Source</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Date</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Description</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Reference</th>
              <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">Amount</th>
            </tr>
          </thead>
          <tbody>
            {exc.transactions.map((t) => (
              <tr key={t.id} className="border-b border-gray-50 hover:bg-gray-50">
                <td className="px-4 py-3">
                  <span className="rounded bg-spot-navy/10 px-1.5 py-0.5 text-xs font-medium text-spot-navy">
                    {t.source}
                  </span>
                </td>
                <td className="px-4 py-3 text-gray-600">{formatDate(t.transaction_date)}</td>
                <td className="px-4 py-3 text-gray-800 max-w-xs truncate">{t.description}</td>
                <td className="px-4 py-3 text-gray-500 font-mono text-xs">{t.reference ?? '—'}</td>
                <td className="px-4 py-3 text-right tabular-nums font-medium">
                  {formatCurrency(t.amount)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
