import { useSources } from '@/api/queries'
import { SOURCE_LABELS } from '@/lib/utils'
import { formatDateTime } from '@/lib/utils'
import { Database, CheckCircle2, AlertTriangle, Loader2 } from 'lucide-react'

export function DataPage() {
  const { data: sources, isLoading, error } = useSources()

  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-spot-navy">Data Sources</h1>
        <p className="text-sm text-gray-500 mt-1">
          Financial records ingested for the current close period
        </p>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="animate-spin text-spot-blue" size={28} />
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
          <AlertTriangle className="mx-auto mb-2 text-red-500" size={20} />
          <p className="text-sm text-red-700">Failed to load source data.</p>
        </div>
      ) : !sources || sources.length === 0 ? (
        <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
          <Database className="mx-auto mb-3 text-gray-300" size={32} />
          <p className="text-gray-500 text-sm">No data sources loaded yet.</p>
          <p className="text-gray-400 text-xs mt-1">Initialize a reconciliation run from the Dashboard.</p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {sources.map((src) => (
            <div
              key={src.source}
              className="rounded-lg border border-gray-200 bg-white p-5"
            >
              <div className="flex items-start justify-between mb-3">
                <div className="flex items-center gap-2">
                  <Database className="text-spot-blue" size={16} />
                  <h3 className="text-sm font-semibold text-spot-navy">
                    {SOURCE_LABELS[src.source] ?? src.source}
                  </h3>
                </div>
                <div className="flex items-center gap-1 text-green-600">
                  <CheckCircle2 size={14} />
                  <span className="text-xs font-medium">Loaded</span>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3 mb-3">
                <div className="text-center rounded bg-spot-cream p-2">
                  <div className="text-lg font-semibold text-spot-navy">{src.total_rows.toLocaleString()}</div>
                  <div className="text-xs text-gray-500">Total rows</div>
                </div>
                <div className="text-center rounded bg-spot-cream p-2">
                  <div className="text-lg font-semibold text-green-700">{src.valid_rows.toLocaleString()}</div>
                  <div className="text-xs text-gray-500">Valid</div>
                </div>
                <div className="text-center rounded bg-spot-cream p-2">
                  <div className={`text-lg font-semibold ${src.rejected_rows > 0 ? 'text-red-600' : 'text-gray-400'}`}>
                    {src.rejected_rows.toLocaleString()}
                  </div>
                  <div className="text-xs text-gray-500">Rejected</div>
                </div>
              </div>

              <div className="border-t border-gray-100 pt-3 flex items-center justify-between">
                <span className="text-xs text-gray-400 font-mono">{src.filename}</span>
                <span className="text-xs text-gray-400">{formatDateTime(src.ingested_at)}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="mt-6 rounded-lg border border-spot-slate/40 bg-white p-4">
        <p className="text-xs text-gray-500">
          <strong>V1:</strong> CSV-based ingestion. Future versions may connect directly to ERP systems,
          bank APIs, payment processors, or data warehouses through adapter integrations.
        </p>
      </div>
    </div>
  )
}
