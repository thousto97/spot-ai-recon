import { useNavigate } from 'react-router-dom'
import { useLatestRun, useTriggerRun, useExceptionAnalytics, useDataStatus } from '@/api/queries'
import { formatCurrency, formatCompact } from '@/lib/utils'
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  ArrowRight,
  Database,
  Play,
  RefreshCw,
} from 'lucide-react'
import type { DataReadiness } from '@/types/api'

// ─── Metric card ─────────────────────────────────────────────────────────────

function MetricCard({
  label,
  value,
  sub,
  accent,
  onClick,
}: {
  label: string
  value: string | number
  sub?: string
  accent?: boolean
  onClick?: () => void
}) {
  return (
    <div
      className={`rounded-lg border p-5 bg-white transition-colors ${
        accent ? 'border-spot-blue' : 'border-gray-200'
      } ${onClick ? 'cursor-pointer hover:border-spot-blue/60 hover:bg-spot-cream/30' : ''}`}
      onClick={onClick}
    >
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">{label}</p>
      <p className={`text-2xl font-semibold ${accent ? 'text-spot-navy' : 'text-gray-900'}`}>{value}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
      {onClick && <p className="text-xs text-spot-blue mt-1">View →</p>}
    </div>
  )
}

// ─── Close Progress bar ───────────────────────────────────────────────────────

function CloseProgress({
  matched,
  total,
  pct,
}: {
  matched: number
  total: number
  pct: number
}) {
  const clampedPct = Math.min(100, Math.max(0, pct))
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-6">
      <div className="flex items-start justify-between mb-3">
        <div>
          <h2 className="text-sm font-semibold text-gray-700">Close Progress</h2>
          <p className="text-xs text-gray-400 mt-0.5">Deterministic reconciliation results</p>
        </div>
        <div className="text-right">
          <span className="text-3xl font-bold text-spot-navy">{pct.toFixed(1)}%</span>
          <p className="text-xs text-gray-500">Auto-Reconciled</p>
        </div>
      </div>

      {/* Progress bar */}
      <div className="h-3 w-full rounded-full bg-gray-100 overflow-hidden mb-3">
        <div
          className="h-full rounded-full bg-spot-navy transition-all duration-500"
          style={{ width: `${clampedPct}%` }}
        />
      </div>

      {/* Counts row */}
      <div className="grid grid-cols-3 gap-4 text-center">
        <div>
          <p className="text-lg font-semibold text-spot-navy">{matched.toLocaleString()}</p>
          <p className="text-xs text-gray-400">Auto-Reconciled</p>
        </div>
        <div>
          <p className="text-lg font-semibold text-gray-700">{total.toLocaleString()}</p>
          <p className="text-xs text-gray-400">Total Analyzed</p>
        </div>
        <div>
          <p className="text-lg font-semibold text-amber-600">{(total - matched).toLocaleString()}</p>
          <p className="text-xs text-gray-400">Unreconciled Transactions</p>
        </div>
      </div>
    </div>
  )
}

// ─── Work Queue Summary ───────────────────────────────────────────────────────

interface QueueRow {
  label: string
  count: number
  exposure: number
  link: string
  highlight?: boolean
  urgent?: boolean
}

function WorkQueueRow({ row, onClick }: { row: QueueRow; onClick: () => void }) {
  return (
    <tr
      className={`border-b border-gray-100 cursor-pointer transition-colors hover:bg-spot-cream/40 ${
        row.urgent ? 'bg-amber-50/40' : ''
      }`}
      onClick={onClick}
    >
      <td className="px-5 py-4">
        <span className={`text-sm font-medium ${row.urgent ? 'text-amber-800' : 'text-gray-800'}`}>
          {row.label}
        </span>
      </td>
      <td className="px-5 py-4 text-right">
        <span className={`text-sm font-semibold tabular-nums ${
          row.urgent ? 'text-amber-700' : row.highlight ? 'text-spot-navy' : 'text-gray-700'
        }`}>
          {row.count === 0 ? (
            <span className="text-gray-300">—</span>
          ) : (
            row.count.toLocaleString()
          )}
        </span>
      </td>
      <td className="px-5 py-4 text-right">
        <span className="text-sm tabular-nums text-gray-600">
          {row.exposure > 0 ? formatCompact(row.exposure) : <span className="text-gray-300">—</span>}
        </span>
      </td>
      <td className="px-5 py-4 text-right">
        {row.count > 0 && (
          <ArrowRight size={14} className="text-spot-blue ml-auto" />
        )}
      </td>
    </tr>
  )
}

function WorkQueueSummary({
  analytics,
  navigate,
}: {
  analytics: {
    needs_investigation_count: number
    needs_investigation_exposure: string
    ready_for_review_count: number
    ready_for_review_exposure: string
    requires_review_count: number
    requires_review_exposure: string
    escalated_count: number
    escalated_exposure: string
    resolved_count: number
  }
  navigate: ReturnType<typeof useNavigate>
}) {
  const rows: QueueRow[] = [
    {
      label: 'Needs Investigation',
      count: analytics.needs_investigation_count,
      exposure: parseFloat(analytics.needs_investigation_exposure),
      link: '/spotlight?investigated=false',
      highlight: analytics.needs_investigation_count > 0,
    },
    {
      label: 'Ready for Review',
      count: analytics.ready_for_review_count,
      exposure: parseFloat(analytics.ready_for_review_exposure),
      link: '/spotlight?status=READY_FOR_REVIEW',
      highlight: analytics.ready_for_review_count > 0,
      urgent: analytics.ready_for_review_count > 0,
    },
    {
      label: 'Requires Review',
      count: analytics.requires_review_count,
      exposure: parseFloat(analytics.requires_review_exposure),
      link: '/spotlight?status=REQUIRES_REVIEW',
    },
    {
      label: 'Escalated',
      count: analytics.escalated_count,
      exposure: parseFloat(analytics.escalated_exposure),
      link: '/spotlight?status=ESCALATED',
    },
    {
      label: 'Resolved',
      count: analytics.resolved_count,
      exposure: 0,
      link: '/resolutions',
      highlight: analytics.resolved_count > 0,
    },
  ]

  return (
    <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
      <div className="border-b border-gray-200 px-5 py-3 bg-gray-50 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-gray-700">Work Queue</h2>
          <p className="text-xs text-gray-400 mt-0.5">Where does work remain?</p>
        </div>
        <span className="text-xs text-gray-400">Click a row to open Spotlight</span>
      </div>
      <table className="w-full">
        <thead>
          <tr className="border-b border-gray-100 bg-gray-50/50">
            <th className="px-5 py-2.5 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Queue</th>
            <th className="px-5 py-2.5 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">Items</th>
            <th className="px-5 py-2.5 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">Exposure</th>
            <th className="px-5 py-2.5 w-8" />
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <WorkQueueRow
              key={row.label}
              row={row}
              onClick={() => navigate(row.link)}
            />
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ─── Pre-run state ────────────────────────────────────────────────────────────

function PreRunDashboard({
  dataStatus,
  onRun,
  isRunning,
  error,
}: {
  dataStatus: DataReadiness | undefined
  onRun: () => void
  isRunning: boolean
  error: Error | null
}) {
  const sourceLabelMap: Record<string, string> = {
    GL: 'General Ledger',
    BANK: 'Bank Transactions',
    AP: 'AP / Payment Register',
    PROCESSOR: 'Processor Settlements',
  }
  const sourceOrder = ['GL', 'BANK', 'AP', 'PROCESSOR']
  const sources = dataStatus?.sources ?? []
  const ordered = sourceOrder.map(
    (src) => sources.find((s) => s.source === src) ?? { source: src, label: sourceLabelMap[src] ?? src, available: false, row_estimate: 0, filename: '' }
  )
  const anyAvailable = ordered.some((s) => s.available)

  return (
    <div className="p-8 max-w-2xl mx-auto">
      {/* Period header */}
      <div className="mb-8 text-center">
        <h1 className="text-3xl font-semibold text-spot-navy mb-1">November 2026 Close</h1>
        <p className="text-sm text-gray-500">Financial reconciliation for period 2026-11</p>
      </div>

      {/* Source data status card */}
      <div className="rounded-lg border border-gray-200 bg-white overflow-hidden mb-6">
        <div className="border-b border-gray-200 px-5 py-3 bg-gray-50 flex items-center gap-2">
          <Database size={15} className="text-spot-navy" />
          <h2 className="text-sm font-semibold text-gray-700">Financial Data Sources</h2>
          {anyAvailable && (
            <span className="ml-auto inline-flex items-center gap-1 text-xs text-green-700">
              <CheckCircle2 size={12} /> Data ready
            </span>
          )}
        </div>
        <div className="divide-y divide-gray-100">
          {ordered.map((src) => (
            <div key={src.source} className="flex items-center justify-between px-5 py-3">
              <div className="flex items-center gap-2">
                <div className={`w-2 h-2 rounded-full ${src.available ? 'bg-green-500' : 'bg-gray-200'}`} />
                <span className="text-sm text-gray-800">{src.label}</span>
              </div>
              <span className="text-xs tabular-nums text-gray-500">
                {src.available ? `${src.row_estimate.toLocaleString()} records` : 'Not available'}
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* Explanation */}
      <div className="rounded-lg border border-spot-slate/40 bg-spot-cream/40 p-4 mb-6 text-sm text-gray-700">
        <p>
          <strong>Spot</strong> will apply deterministic accounting rules to automatically reconcile transactions
          that can be proven from the available financial evidence — using exact matching, approved tolerances,
          processor-fee arithmetic, and supported multi-record relationships.
        </p>
        <p className="mt-2 text-xs text-gray-500">
          Records that cannot be automatically reconciled are sent to Spotlight for review.
          No AI is used during reconciliation.
        </p>
      </div>

      {/* Error */}
      {error && (
        <div className="mb-4 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-3">
          <AlertTriangle size={14} className="text-red-500 mt-0.5 shrink-0" />
          <p className="text-sm text-red-700">{error.message}</p>
        </div>
      )}

      {/* CTA */}
      <button
        onClick={onRun}
        disabled={isRunning || !anyAvailable}
        className="w-full flex items-center justify-center gap-2 rounded-lg bg-spot-navy px-6 py-4 text-base font-semibold text-white hover:bg-spot-navy/90 disabled:opacity-50 transition-colors"
      >
        {isRunning ? (
          <>
            <Loader2 className="animate-spin" size={18} />
            Reconciling November 2026…
          </>
        ) : (
          <>
            <Play size={18} />
            Run Reconciliation
          </>
        )}
      </button>

      {isRunning && (
        <p className="text-center text-xs text-gray-400 mt-3">
          Applying deterministic matching and accounting rules…
        </p>
      )}

      {!anyAvailable && !isRunning && (
        <p className="text-center text-xs text-red-500 mt-3">
          No source data files found. Run the seed data generator first.
        </p>
      )}
    </div>
  )
}

// ─── Reconciliation complete card ─────────────────────────────────────────────

function ReconciliationCompleteCard({
  matched,
  total,
  exceptionRecords,
  pct,
  onReview,
}: {
  matched: number
  total: number
  exceptionRecords: number
  pct: number
  onReview: () => void
}) {
  return (
    <div className="rounded-lg border border-green-200 bg-green-50 p-6 mb-5">
      <div className="flex items-start gap-3 mb-4">
        <CheckCircle2 size={20} className="text-green-600 mt-0.5 shrink-0" />
        <div>
          <h2 className="text-base font-semibold text-green-800">Reconciliation Complete</h2>
          <p className="text-sm text-green-700 mt-0.5">
            Spot applied deterministic accounting rules to automatically reconcile provable transactions.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-4 text-center mb-5">
        <div className="rounded-md bg-white border border-green-200 py-3 px-2">
          <p className="text-2xl font-bold text-spot-navy">{pct.toFixed(1)}%</p>
          <p className="text-xs text-gray-500 mt-0.5">Auto-Reconciled</p>
        </div>
        <div className="rounded-md bg-white border border-green-200 py-3 px-2">
          <p className="text-xl font-semibold text-gray-800">{matched.toLocaleString()}</p>
          <p className="text-xs text-gray-500 mt-0.5">of {total.toLocaleString()} transactions</p>
        </div>
        <div className="rounded-md bg-white border border-amber-100 py-3 px-2">
          <p className="text-xl font-semibold text-amber-700">{exceptionRecords.toLocaleString()}</p>
          <p className="text-xs text-gray-500 mt-0.5">exception records to review</p>
        </div>
      </div>

      <button
        onClick={onReview}
        className="w-full flex items-center justify-center gap-2 rounded-md bg-spot-navy px-4 py-3 text-sm font-semibold text-white hover:bg-spot-navy/90 transition-colors"
      >
        Review Exceptions in Spotlight
        <ArrowRight size={15} />
      </button>
    </div>
  )
}

// ─── Main Dashboard ───────────────────────────────────────────────────────────

export function Dashboard() {
  const navigate = useNavigate()
  const { data: run, isLoading: runLoading, error: runError } = useLatestRun()
  const { data: analytics } = useExceptionAnalytics()
  const { data: dataStatus } = useDataStatus()
  const trigger = useTriggerRun()

  // Show "just completed" banner for one render cycle after a fresh trigger success.
  // We track it via trigger.isSuccess which is true until the user navigates away.
  const justCompleted = trigger.isSuccess

  const highMaterialityCount = analytics?.by_materiality?.HIGH ?? 0
  const totalExposure = analytics?.total_exposure ? parseFloat(analytics.total_exposure) : 0

  // ── Loading ──
  if (runLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2 className="animate-spin text-spot-blue" size={32} />
      </div>
    )
  }

  // ── Running state ──
  if (trigger.isPending) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-6 p-8">
        <img
          src="/spot_loading_chase_second.gif"
          alt="Spot is reconciling…"
          className="h-20 w-auto"
          onError={(e) => {
            (e.target as HTMLImageElement).style.display = 'none'
          }}
        />
        <div className="text-center">
          <p className="text-xl font-semibold text-spot-navy">Spot is reconciling November 2026…</p>
          <p className="text-sm text-gray-500 mt-1">Applying deterministic matching and accounting rules</p>
          <p className="text-xs text-gray-400 mt-2 inline-flex items-center gap-1">
            <span className="inline-block w-1.5 h-1.5 rounded-full bg-green-500" />
            No AI involved — deterministic reconciliation only
          </p>
        </div>
      </div>
    )
  }

  // ── Pre-run state: no run exists (or failed) ──
  if (!run || runError) {
    return (
      <PreRunDashboard
        dataStatus={dataStatus}
        onRun={() => trigger.mutate()}
        isRunning={trigger.isPending}
        error={trigger.isError ? trigger.error : null}
      />
    )
  }

  // ── Completed run ──
  return (
    <div className="p-8">
      {/* Page header */}
      <div className="mb-6 flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-spot-navy">Close Dashboard</h1>
          <p className="text-sm text-gray-500 mt-1">
            {run.period} Close &nbsp;·&nbsp;
            <span className={run.status === 'COMPLETE' ? 'text-green-600' : 'text-amber-600'}>
              {run.status}
            </span>
          </p>
        </div>
        {/* Re-run button — secondary, explicit */}
        <button
          onClick={() => trigger.mutate()}
          disabled={trigger.isPending}
          className="flex items-center gap-1.5 rounded-md border border-gray-200 bg-white px-3 py-1.5 text-xs text-gray-600 hover:border-gray-300 disabled:opacity-50"
          title="Re-process the current period (idempotent)"
        >
          <RefreshCw size={12} />
          Re-run Reconciliation
        </button>
      </div>

      {/* Reconciliation-complete banner — shown immediately after a successful trigger */}
      {justCompleted && (
        <ReconciliationCompleteCard
          matched={run.matched_count}
          total={run.total_transactions}
          exceptionRecords={analytics?.total_exceptions ?? run.unresolved_count}
          pct={run.reconciliation_pct}
          onReview={() => navigate('/spotlight')}
        />
      )}

      {/* KPI cards */}
      <div className="grid grid-cols-2 gap-4 mb-5 lg:grid-cols-4">
        <MetricCard
          label="Transactions Analyzed"
          value={run.total_transactions.toLocaleString()}
          accent
        />
        <MetricCard
          label="Unresolved Exceptions"
          value={run.unresolved_count.toLocaleString()}
          sub="Requiring attention"
          onClick={() => navigate('/spotlight')}
        />
        <MetricCard
          label="Total Exposure"
          value={formatCompact(totalExposure)}
          sub={formatCurrency(totalExposure)}
        />
        <MetricCard
          label="High Materiality"
          value={highMaterialityCount.toLocaleString()}
          sub="Priority review required"
          onClick={() => navigate('/spotlight?materiality=HIGH')}
        />
      </div>

      {/* Close Progress + Work Queue — two-column layout */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2 mb-6">
        <CloseProgress
          matched={run.matched_count}
          total={run.total_transactions}
          pct={run.reconciliation_pct}
        />

        {analytics ? (
          <WorkQueueSummary analytics={analytics} navigate={navigate} />
        ) : (
          <div className="rounded-lg border border-gray-200 bg-white p-6 flex items-center justify-center">
            <Loader2 className="animate-spin text-spot-blue" size={20} />
          </div>
        )}
      </div>

      {/* Attention banner */}
      {highMaterialityCount > 0 && (
        <div
          className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 cursor-pointer hover:bg-amber-100 transition-colors"
          onClick={() => navigate('/spotlight?materiality=HIGH')}
        >
          <AlertTriangle className="mt-0.5 shrink-0 text-amber-600" size={16} />
          <div>
            <p className="text-sm font-medium text-amber-800">
              {highMaterialityCount} high-materiality exception{highMaterialityCount > 1 ? 's' : ''} require attention
            </p>
            <p className="text-xs text-amber-700 mt-0.5">
              Click to open Spotlight filtered to high-materiality exceptions.
            </p>
          </div>
        </div>
      )}

      {run.matched_count > 0 && highMaterialityCount === 0 && !justCompleted && (
        <div className="flex items-start gap-3 rounded-lg border border-green-200 bg-green-50 p-4">
          <CheckCircle2 className="mt-0.5 shrink-0 text-green-600" size={16} />
          <p className="text-sm text-green-800">
            No high-materiality exceptions detected. Proceed to Spotlight for full exception review.
          </p>
        </div>
      )}
    </div>
  )
}
