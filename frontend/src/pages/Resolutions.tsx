import { useNavigate } from 'react-router-dom'
import { useResolutions } from '@/api/queries'
import { formatCurrency, formatDateTime, EXCEPTION_LABELS, STATUS_LABELS } from '@/lib/utils'
import { CheckSquare, Loader2, AlertTriangle, CheckCircle2, XCircle, ArrowUpCircle, MessageSquare, MinusCircle } from 'lucide-react'
import type { HumanResolution, ResolutionAction, ResolutionType } from '@/types/api'

const RESOLUTION_TYPE_LABELS: Record<ResolutionType, string> = {
  NO_ADJUSTMENT_REQUIRED: 'No Adjustment Required',
  RECLASSIFICATION: 'Reclassification',
  TIMING_ITEM: 'Timing Item',
  DUPLICATE_CORRECTION: 'Duplicate Correction',
  MISSING_ENTRY: 'Missing Entry',
  OTHER: 'Other',
}

// ─── Action display ───────────────────────────────────────────────────────────

const ACTION_DISPLAY: Record<ResolutionAction, { label: string; icon: React.ReactNode; badgeClass: string }> = {
  APPROVED: {
    label: 'Approved',
    icon: <CheckCircle2 size={12} />,
    badgeClass: 'bg-green-100 text-green-800',
  },
  MODIFIED: {
    label: 'Modified & Approved',
    icon: <MessageSquare size={12} />,
    badgeClass: 'bg-spot-navy/10 text-spot-navy',
  },
  REJECTED: {
    label: 'Rejected',
    icon: <XCircle size={12} />,
    badgeClass: 'bg-red-100 text-red-800',
  },
  ESCALATED_BY_HUMAN: {
    label: 'Escalated',
    icon: <ArrowUpCircle size={12} />,
    badgeClass: 'bg-amber-100 text-amber-800',
  },
  RESOLVED_MANUALLY: {
    label: 'Resolved Manually',
    icon: <CheckSquare size={12} />,
    badgeClass: 'bg-teal-100 text-teal-800',
  },
}

function ActionBadge({ action }: { action: ResolutionAction }) {
  const cfg = ACTION_DISPLAY[action]
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ${cfg.badgeClass}`}>
      {cfg.icon}
      {cfg.label}
    </span>
  )
}

// ─── Resolution row ───────────────────────────────────────────────────────────

function ResolutionRow({ item }: { item: HumanResolution }) {
  const navigate = useNavigate()
  return (
    <tr
      className="border-b border-gray-100 hover:bg-spot-cream/50 cursor-pointer transition-colors"
      onClick={() => navigate(`/spotlight/${item.exception_id}`)}
    >
      <td className="px-4 py-4">
        <div className="text-sm font-medium text-spot-navy truncate max-w-[180px]">
          {item.reference ?? item.exception_id.slice(0, 12) + '…'}
        </div>
        <div className="text-xs text-gray-400 mt-0.5">
          {item.exception_type ? EXCEPTION_LABELS[item.exception_type] ?? item.exception_type : '—'}
        </div>
      </td>
      <td className="px-4 py-4">
        <ActionBadge action={item.action} />
      </td>
      <td className="px-4 py-4 text-sm text-gray-700 max-w-xs">
        <p className="truncate" title={item.final_resolution_summary}>{item.final_resolution_summary}</p>
        {item.rationale && (
          <p className="text-xs text-gray-400 mt-0.5 truncate" title={item.rationale}>"{item.rationale}"</p>
        )}
        {item.resolution_type && (
          <p className="mt-1 text-xs text-gray-500">
            {RESOLUTION_TYPE_LABELS[item.resolution_type] ?? item.resolution_type}
          </p>
        )}
        {!item.investigation_id && (
          <p className="mt-1 inline-flex items-center gap-1 text-xs text-gray-400 italic">
            <MinusCircle size={10} /> Not investigated
          </p>
        )}
      </td>
      <td className="px-4 py-4 text-right tabular-nums text-sm font-medium">
        {item.total_exposure ? formatCurrency(item.total_exposure) : '—'}
      </td>
      <td className="px-4 py-4">
        <div className="text-xs font-mono font-semibold text-gray-700">
          {STATUS_LABELS[item.resulting_status] ?? item.resulting_status}
        </div>
        {item.je_validated && (
          <div className="mt-1 inline-flex items-center gap-0.5 text-xs text-green-700">
            <CheckCircle2 size={10} /> JE Balanced
          </div>
        )}
      </td>
      <td className="px-4 py-4">
        <div className="text-xs text-gray-500">{item.actor}</div>
        <div className="text-xs text-gray-400 mt-0.5">{formatDateTime(item.resolved_at)}</div>
      </td>
    </tr>
  )
}

// ─── Summary stats ────────────────────────────────────────────────────────────

function SummaryBar({ resolutions }: { resolutions: HumanResolution[] }) {
  const counts: Partial<Record<ResolutionAction, number>> = {}
  let totalExposure = 0

  for (const r of resolutions) {
    counts[r.action] = (counts[r.action] ?? 0) + 1
    if (r.total_exposure) totalExposure += parseFloat(r.total_exposure)
  }

  const chips: { action: ResolutionAction; count: number }[] = (
    Object.entries(counts) as [ResolutionAction, number][]
  ).map(([action, count]) => ({ action, count }))

  return (
    <div className="flex flex-wrap items-center gap-4 rounded-lg border border-gray-200 bg-white px-5 py-4 mb-6">
      <div>
        <p className="text-xs text-gray-500 uppercase tracking-wide">Total Resolved</p>
        <p className="text-2xl font-semibold text-spot-navy">{resolutions.length}</p>
      </div>
      <div className="h-8 w-px bg-gray-200" />
      <div>
        <p className="text-xs text-gray-500 uppercase tracking-wide">Exposure Resolved</p>
        <p className="text-lg font-semibold text-gray-800">{formatCurrency(totalExposure)}</p>
      </div>
      <div className="h-8 w-px bg-gray-200" />
      <div className="flex flex-wrap gap-2">
        {chips.map(({ action, count }) => (
          <span key={action} className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${ACTION_DISPLAY[action].badgeClass}`}>
            {ACTION_DISPLAY[action].icon} {count} {ACTION_DISPLAY[action].label}
          </span>
        ))}
      </div>
    </div>
  )
}

// ─── Main page ────────────────────────────────────────────────────────────────

export function Resolutions() {
  const { data: resolutions, isLoading, error } = useResolutions()

  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-spot-navy">Resolutions</h1>
        <p className="text-sm text-gray-500 mt-1">
            Completed human decisions — approved, modified, rejected, escalated, or manually resolved exceptions
          </p>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="animate-spin text-spot-blue" size={28} />
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
          <AlertTriangle className="mx-auto mb-2 text-red-500" size={20} />
          <p className="text-sm text-red-700">Failed to load resolutions.</p>
        </div>
      ) : !resolutions || resolutions.length === 0 ? (
        <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
          <CheckSquare className="mx-auto mb-3 text-spot-slate" size={32} />
          <p className="text-sm font-medium text-gray-600">No resolutions yet</p>
          <p className="text-xs text-gray-400 mt-1">
            Investigate an exception with Spot, then approve, modify, reject, or escalate from the Exception Detail page.
          </p>
        </div>
      ) : (
        <>
          <SummaryBar resolutions={resolutions} />

          <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 bg-gray-50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Exception</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Action</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Resolution</th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">Exposure</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Outcome</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">Reviewer</th>
                </tr>
              </thead>
              <tbody>
                {resolutions.map((r) => (
                  <ResolutionRow key={r.id} item={r} />
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-4 rounded-lg border border-spot-slate/40 bg-white p-4">
            <p className="text-xs text-gray-500">
              <strong>Export:</strong> Approved journal entries and accounting actions are ready for export to your ERP or general ledger system.
              Automatic posting is not permitted — all entries require accountant sign-off above.
            </p>
          </div>
        </>
      )}
    </div>
  )
}
