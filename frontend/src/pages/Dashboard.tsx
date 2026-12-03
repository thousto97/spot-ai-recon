import { useNavigate } from 'react-router-dom'
import { useState } from 'react'
import { useLatestRun, useTriggerRun, useExceptionAnalytics } from '@/api/queries'
import { formatCurrency, EXCEPTION_LABELS } from '@/lib/utils'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
  LabelList,
} from 'recharts'
import { AlertTriangle, CheckCircle2, Loader2 } from 'lucide-react'
import type { ExceptionType } from '@/types/api'

const EXCEPTION_COLORS: Record<string, string> = {
  PROCESSOR_FEE: '#8FB6D8',
  DUPLICATE: '#173B5E',
  MISSING_GL: '#dc2626',
  TIMING_DIFFERENCE: '#d97706',
  AMBIGUOUS: '#7c5cd8',
  UNCLASSIFIED: '#A8B9C9',
}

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
      {onClick && <p className="text-xs text-spot-blue mt-1">Click to view →</p>}
    </div>
  )
}

type ChartMode = 'count' | 'exposure'

export function Dashboard() {
  const navigate = useNavigate()
  const { data: run, isLoading, error } = useLatestRun()
  const { data: analytics } = useExceptionAnalytics()
  const trigger = useTriggerRun()
  const [chartMode, setChartMode] = useState<ChartMode>('count')

  const highMaterialityCount = analytics?.by_materiality?.HIGH ?? 0
  const totalExposure = analytics?.total_exposure ? parseFloat(analytics.total_exposure) : 0

  // Build chart data from analytics API
  const chartData = (analytics?.by_type ?? []).map((item) => ({
    name: item.label,
    type: item.exception_type,
    count: item.count,
    exposure: parseFloat(item.total_exposure),
    color: EXCEPTION_COLORS[item.exception_type] ?? '#A8B9C9',
  }))

  const handleChartClick = (data: { type?: string } | null) => {
    if (data?.type) {
      navigate(`/spotlight?type=${data.type}`)
    }
  }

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

      {/* Metric cards row 1 */}
      <div className="grid grid-cols-2 gap-4 mb-4 lg:grid-cols-4">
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
          onClick={() => navigate('/spotlight')}
        />
        <MetricCard
          label="High Materiality"
          value={highMaterialityCount.toLocaleString()}
          sub="Priority review required"
          onClick={() => navigate('/spotlight?materiality=HIGH')}
        />
      </div>

      {/* Metric cards row 2 */}
      <div className="grid grid-cols-1 gap-4 mb-6 lg:grid-cols-3">
        <MetricCard
          label="Total Financial Exposure"
          value={formatCurrency(totalExposure)}
          sub="Across all unresolved exceptions"
        />
        <MetricCard
          label="Investigated by Spot"
          value={(analytics?.investigated_count ?? 0).toLocaleString()}
          sub={
            analytics?.investigated_count
              ? `${analytics.ready_for_review_count} ready · ${analytics.requires_review_count} needs review · ${analytics.escalated_count} escalated`
              : 'Open an exception and click Investigate with Spot'
          }
          accent={!!analytics?.investigated_count}
          onClick={analytics?.investigated_count ? () => navigate('/spotlight?status=READY_FOR_REVIEW') : undefined}
        />
        <MetricCard
          label="Escalated"
          value={(analytics?.escalated_count ?? 0).toLocaleString()}
          sub="Low confidence or insufficient evidence"
          onClick={analytics?.escalated_count ? () => navigate('/spotlight?status=ESCALATED') : undefined}
        />
      </div>

      {/* Exception analytics chart */}
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-sm font-semibold text-gray-700">Exceptions by Type</h2>
            <p className="text-xs text-gray-400 mt-0.5">Click a bar to open Spotlight filtered by type</p>
          </div>
          {/* Count / Exposure toggle */}
          <div className="flex rounded-md border border-gray-200 overflow-hidden text-xs">
            <button
              className={`px-3 py-1.5 transition-colors ${
                chartMode === 'count'
                  ? 'bg-spot-navy text-white'
                  : 'bg-white text-gray-600 hover:bg-gray-50'
              }`}
              onClick={() => setChartMode('count')}
            >
              Count
            </button>
            <button
              className={`px-3 py-1.5 transition-colors border-l border-gray-200 ${
                chartMode === 'exposure'
                  ? 'bg-spot-navy text-white'
                  : 'bg-white text-gray-600 hover:bg-gray-50'
              }`}
              onClick={() => setChartMode('exposure')}
            >
              Exposure
            </button>
          </div>
        </div>
        {chartData.length === 0 ? (
          <div className="flex items-center justify-center h-40 text-gray-400 text-sm">
            No exception data available
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={220}>
            <BarChart
              data={chartData}
              barSize={40}
              margin={{ top: 18, right: 8, left: 0, bottom: 0 }}
              onClick={(payload) => {
                const active = payload?.activePayload?.[0]?.payload
                handleChartClick(active ?? null)
              }}
              className="cursor-pointer"
            >
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis
                tick={{ fontSize: 11 }}
                tickFormatter={
                  chartMode === 'exposure'
                    ? (v: number) => `$${(v / 1000).toFixed(0)}k`
                    : undefined
                }
              />
              <Tooltip
                formatter={(value: number) =>
                  chartMode === 'exposure'
                    ? formatCurrency(value)
                    : value.toLocaleString()
                }
                labelFormatter={(label) => `${label}`}
              />
              <Bar
                dataKey={chartMode === 'count' ? 'count' : 'exposure'}
                radius={[4, 4, 0, 0]}
              >
                {chartData.map((entry, idx) => (
                  <Cell key={idx} fill={entry.color} />
                ))}
                <LabelList
                  dataKey={chartMode === 'count' ? 'count' : 'exposure'}
                  position="top"
                  style={{ fontSize: 11, fill: '#374151', fontWeight: 500 }}
                  formatter={(value: number) =>
                    chartMode === 'exposure'
                      ? `$${(value / 1000).toFixed(0)}k`
                      : value.toLocaleString()
                  }
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* Attention banner */}
      {highMaterialityCount > 0 && (
        <div
          className="mt-6 flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 cursor-pointer hover:bg-amber-100 transition-colors"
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

      {run.matched_count > 0 && highMaterialityCount === 0 && (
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
