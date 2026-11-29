import { useLatestRun, useTriggerRun, useExceptions } from '@/api/queries'
import { formatCurrency } from '@/lib/utils'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts'
import { TrendingUp, AlertTriangle, CheckCircle2, Loader2 } from 'lucide-react'

function MetricCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string
  value: string | number
  sub?: string
  accent?: boolean
}) {
  return (
    <div className={`rounded-lg border p-5 bg-white ${accent ? 'border-spot-blue' : 'border-gray-200'}`}>
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">{label}</p>
      <p className={`text-2xl font-semibold ${accent ? 'text-spot-navy' : 'text-gray-900'}`}>{value}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
    </div>
  )
}

export function Dashboard() {
  const { data: run, isLoading, error } = useLatestRun()
  const { data: exceptions } = useExceptions()
  const trigger = useTriggerRun()

  const highMateriality = exceptions?.filter((e) => e.materiality === 'HIGH').length ?? 0
  const totalExposure = exceptions?.reduce((acc, e) => acc + parseFloat(e.total_exposure), 0) ?? 0

  const chartData = run
    ? [
        { name: 'Reconciled', value: run.matched_count, color: '#8FB6D8' },
        { name: 'Unresolved', value: run.unresolved_count, color: '#A8B9C9' },
      ]
    : []

  if (isLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2 className="animate-spin text-spot-blue" size={32} />
      </div>
    )
  }

  if (error || !run) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-4">
        <div className="text-center">
          <p className="text-gray-500 mb-2">No reconciliation data yet.</p>
          <p className="text-sm text-gray-400">Generate seed data, then initialize the run.</p>
        </div>
        <button
          onClick={() => trigger.mutate()}
          disabled={trigger.isPending}
          className="flex items-center gap-2 rounded-md bg-spot-navy px-4 py-2 text-sm text-white hover:bg-spot-navy/90 disabled:opacity-50"
        >
          {trigger.isPending ? <Loader2 className="animate-spin" size={14} /> : null}
          Initialize Reconciliation Run
        </button>
        {trigger.isError && (
          <p className="text-sm text-red-600">Error: {trigger.error.message}</p>
        )}
      </div>
    )
  }

  return (
    <div className="p-8">
      {/* Page header */}
      <div className="mb-8">
        <div className="flex items-start justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-spot-navy">Close Dashboard</h1>
            <p className="text-sm text-gray-500 mt-1">
              {run.period} Close &nbsp;·&nbsp;
              <span className={run.status === 'COMPLETE' ? 'text-green-600' : 'text-amber-600'}>
                {run.status}
              </span>
            </p>
          </div>
          <div className="text-right">
            <div className="text-3xl font-bold text-spot-navy">{run.reconciliation_pct}%</div>
            <div className="text-xs text-gray-500">Reconciled</div>
          </div>
        </div>
      </div>

      {/* Metric cards */}
      <div className="grid grid-cols-2 gap-4 mb-8 lg:grid-cols-4">
        <MetricCard
          label="Transactions Analyzed"
          value={run.total_transactions.toLocaleString()}
          accent
        />
        <MetricCard
          label="Reconciled"
          value={run.matched_count.toLocaleString()}
          sub={`${run.reconciliation_pct}% of total`}
        />
        <MetricCard
          label="Unresolved Exceptions"
          value={run.unresolved_count.toLocaleString()}
          sub="Requiring attention"
        />
        <MetricCard
          label="High Materiality"
          value={highMateriality.toLocaleString()}
          sub="Priority review required"
        />
      </div>

      {/* Second row */}
      <div className="grid grid-cols-1 gap-4 mb-8 lg:grid-cols-3">
        <MetricCard
          label="Total Financial Exposure"
          value={formatCurrency(totalExposure)}
          sub="Across all unresolved exceptions"
        />
        <MetricCard
          label="AI Investigations"
          value="—"
          sub="Available in Phase 3"
        />
        <MetricCard
          label="Exceptions Resolved"
          value="0"
          sub="Pending accountant review"
        />
      </div>

      {/* Chart */}
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h2 className="text-sm font-semibold text-gray-700 mb-4">Reconciliation Breakdown</h2>
        <ResponsiveContainer width="100%" height={160}>
          <BarChart data={chartData} barSize={48}>
            <XAxis dataKey="name" tick={{ fontSize: 12 }} />
            <YAxis tick={{ fontSize: 12 }} />
            <Tooltip formatter={(v: number) => v.toLocaleString()} />
            <Bar dataKey="value" radius={[4, 4, 0, 0]}>
              {chartData.map((entry, idx) => (
                <Cell key={idx} fill={entry.color} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Attention banner */}
      {highMateriality > 0 && (
        <div className="mt-6 flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4">
          <AlertTriangle className="mt-0.5 shrink-0 text-amber-600" size={16} />
          <div>
            <p className="text-sm font-medium text-amber-800">
              {highMateriality} high-materiality exception{highMateriality > 1 ? 's' : ''} require attention
            </p>
            <p className="text-xs text-amber-700 mt-0.5">
              Open Spotlight to view and investigate.
            </p>
          </div>
        </div>
      )}

      {run.matched_count > 0 && highMateriality === 0 && (
        <div className="mt-6 flex items-start gap-3 rounded-lg border border-green-200 bg-green-50 p-4">
          <CheckCircle2 className="mt-0.5 shrink-0 text-green-600" size={16} />
          <p className="text-sm text-green-800">
            No high-materiality exceptions detected. Proceed to Spotlight for full exception review.
          </p>
        </div>
      )}
    </div>
  )
}
