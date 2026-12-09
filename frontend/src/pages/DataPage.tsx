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

      {/* Demo Environment Disclosure */}
      <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-5">
        <div className="flex items-start gap-3">
          <AlertTriangle className="text-amber-500 mt-0.5 shrink-0" size={16} />
          <div>
            <p className="text-sm font-semibold text-amber-800 mb-2">Demo Environment — Synthetic Data</p>
            <div className="text-xs text-amber-700 space-y-1.5">
              <p>
                All financial data in this environment is <strong>synthetically generated</strong> for demonstration purposes only.
                No real transactions, account numbers, or business entities are represented.
              </p>
              <p>
                <strong>Seed data scenario coverage:</strong> Five scenarios exercise distinct reconciliation and
                exception-handling paths through the deterministic engine:
                Processor Fee (correctly reconciled — no exception raised),
                Duplicate Transaction, Missing GL, Timing Difference, and Ambiguous/Miscoded Transaction.
                Unresolved exceptions may be investigated with IBM Granite via Spot's AI investigation layer;
                the Processor Fee scenario is resolved deterministically and does not require AI.
              </p>
              <p>
                <strong>Amounts:</strong> AP payments range from approximately $150–$8,500. The materiality HIGH threshold
                is $5,000 — an illustrative configurable threshold appropriate to this synthetic transaction environment.
                Production thresholds are established by organizational accounting policy.
              </p>
              <p>
                <strong>AI provider:</strong> When <code className="bg-amber-100 rounded px-1 font-mono">SPOT_AI_PROVIDER=mock</code> is set
                (default), Spot's investigation responses are deterministic mock outputs — no external API calls are made.
                Set <code className="bg-amber-100 rounded px-1 font-mono">SPOT_AI_PROVIDER=watsonx</code> and configure
                credentials to use IBM watsonx Granite for live AI inference.
              </p>
              <p>
                <strong>Not for production use.</strong> This prototype is a competition proof-of-concept.
                It is not an audited accounting system and should not be used to process real financial data.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
