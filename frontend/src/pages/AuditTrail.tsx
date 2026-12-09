import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuditTrail } from '@/api/queries'
import { formatDateTime, EXCEPTION_LABELS, STATUS_LABELS } from '@/lib/utils'
import { Clock, Loader2, AlertTriangle, Bot, User, Cpu, Search, ChevronLeft, ChevronRight, X } from 'lucide-react'
import type { AuditLogEntry, AuditEventType } from '@/types/api'

// ─── Event type display ───────────────────────────────────────────────────────

const EVENT_LABELS: Record<AuditEventType, string> = {
  RUN_COMPLETED: 'Run Completed',
  EXCEPTION_CREATED: 'Exception Created',
  INVESTIGATION_COMPLETED: 'Investigation Completed',
  INVESTIGATION_REFRESHED: 'Investigation Refreshed',
  STATUS_CHANGED: 'Status Changed',
  RESOLUTION_APPROVED: 'Resolution Approved',
  RESOLUTION_MODIFIED: 'Resolution Modified',
  FINDING_REJECTED: 'Finding Rejected',
  HUMAN_ESCALATED: 'Escalated by Human',
  EXCEPTION_RESOLVED: 'Exception Resolved',
  MANUAL_RESOLUTION: 'Manually Resolved',
}

const EVENT_COLOR: Record<AuditEventType, string> = {
  RUN_COMPLETED: 'bg-gray-200',
  EXCEPTION_CREATED: 'bg-spot-slate',
  INVESTIGATION_COMPLETED: 'bg-spot-blue',
  INVESTIGATION_REFRESHED: 'bg-spot-blue/60',
  STATUS_CHANGED: 'bg-gray-400',
  RESOLUTION_APPROVED: 'bg-green-500',
  RESOLUTION_MODIFIED: 'bg-spot-navy',
  FINDING_REJECTED: 'bg-red-400',
  HUMAN_ESCALATED: 'bg-amber-400',
  EXCEPTION_RESOLVED: 'bg-green-600',
  MANUAL_RESOLUTION: 'bg-teal-500',
}

function ActorIcon({ actor }: { actor: string }) {
  if (actor === 'SPOT_AI') return <Bot size={13} className="text-spot-blue" />
  if (actor === 'SYSTEM') return <Cpu size={13} className="text-gray-400" />
  return <User size={13} className="text-spot-navy" />
}

function ActorLabel({ actor }: { actor: string }) {
  if (actor === 'SPOT_AI') return <span className="text-spot-blue font-medium">Spot AI</span>
  if (actor === 'SYSTEM') return <span className="text-gray-400">System</span>
  return <span className="text-spot-navy font-medium">{actor}</span>
}

// ─── Actor card styling ───────────────────────────────────────────────────────

function actorCardClass(actor: string): string {
  if (actor === 'SPOT_AI') return 'border-spot-blue/25 bg-spot-blue/[0.03]'
  if (actor === 'SYSTEM') return 'border-gray-200 bg-gray-50/60'
  return 'border-gray-200 bg-white'
}

// ─── Single event card ────────────────────────────────────────────────────────

function AuditRow({ entry }: { entry: AuditLogEntry }) {
  const navigate = useNavigate()
  const dotColorClass = EVENT_COLOR[entry.event_type] ?? 'bg-gray-300'

  const prevLabel = entry.previous_status ? (STATUS_LABELS[entry.previous_status] ?? entry.previous_status) : null
  const newLabel = entry.new_status ? (STATUS_LABELS[entry.new_status] ?? entry.new_status) : null
  const showTransition = prevLabel && newLabel && entry.previous_status !== entry.new_status

  return (
    <div className={`rounded-md border px-4 py-3 ${actorCardClass(entry.actor)}`}>
      <div className="flex items-start gap-3">
        {/* Colored dot */}
        <div className={`mt-1.5 w-2 h-2 rounded-full shrink-0 ${dotColorClass}`} />

        <div className="flex-1 min-w-0">
          {/* Top row: event label + actor + timestamp */}
          <div className="flex items-start justify-between gap-3 flex-wrap mb-1">
            <span className="text-xs font-semibold text-gray-600 uppercase tracking-wide">
              {EVENT_LABELS[entry.event_type] ?? entry.event_type}
            </span>
            <div className="flex items-center gap-1.5 text-xs text-gray-500 shrink-0">
              <ActorIcon actor={entry.actor} />
              <ActorLabel actor={entry.actor} />
              <span className="text-gray-300">·</span>
              <span className="text-gray-400">{formatDateTime(entry.occurred_at)}</span>
            </div>
          </div>

          {/* Summary */}
          <p className="text-sm text-gray-800 leading-relaxed">{entry.summary}</p>

          {/* Status transition */}
          {showTransition && (
            <p className="text-xs text-gray-400 mt-1">
              <span className="font-mono">{prevLabel}</span>
              {' → '}
              <span className="font-mono font-semibold text-gray-600">{newLabel}</span>
            </p>
          )}

          {/* Reference / exception link */}
          {entry.exception_id && (
            <button
              onClick={() => navigate(`/spotlight/${entry.exception_id}`)}
              className="text-xs text-spot-blue hover:underline mt-1 block truncate max-w-sm"
            >
              {entry.reference ?? entry.exception_id.slice(0, 12) + '…'}
              {entry.exception_type && ` · ${EXCEPTION_LABELS[entry.exception_type] ?? entry.exception_type}`}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

// ─── Pagination ───────────────────────────────────────────────────────────────

const PAGE_SIZE = 25

function Pagination({
  page,
  total,
  onPage,
}: {
  page: number
  total: number
  onPage: (p: number) => void
}) {
  const totalPages = Math.ceil(total / PAGE_SIZE)
  if (totalPages <= 1) return null
  const start = (page - 1) * PAGE_SIZE + 1
  const end = Math.min(page * PAGE_SIZE, total)

  return (
    <div className="flex items-center justify-between px-5 py-3 border-t border-gray-100 bg-white">
      <span className="text-xs text-gray-500">
        Showing {start}–{end} of {total.toLocaleString()} events
      </span>
      <div className="flex items-center gap-1">
        <button onClick={() => onPage(page - 1)} disabled={page <= 1}
          className="rounded p-1 text-gray-400 hover:text-spot-navy disabled:opacity-30">
          <ChevronLeft size={16} />
        </button>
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
              <button key={p} onClick={() => onPage(p)}
                className={`rounded px-2.5 py-1 text-xs font-medium ${p === page ? 'bg-spot-navy text-white' : 'text-gray-600 hover:bg-gray-100'}`}>
                {p}
              </button>
            )
          )}
        <button onClick={() => onPage(page + 1)} disabled={page >= totalPages}
          className="rounded p-1 text-gray-400 hover:text-spot-navy disabled:opacity-30">
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  )
}

// ─── Scope selector ───────────────────────────────────────────────────────────

type Scope = 'human_ai' | 'all' | 'human' | 'spot_ai' | 'system'

const SCOPE_OPTIONS: { value: Scope; label: string }[] = [
  { value: 'human_ai', label: 'Human + Spot AI' },
  { value: 'human', label: 'Human Decisions' },
  { value: 'spot_ai', label: 'Spot AI' },
  { value: 'all', label: 'All Activity' },
  { value: 'system', label: 'System' },
]

const EVENT_TYPE_OPTIONS: { value: AuditEventType | ''; label: string }[] = [
  { value: '', label: 'All Events' },
  { value: 'INVESTIGATION_COMPLETED', label: 'Investigation Completed' },
  { value: 'INVESTIGATION_REFRESHED', label: 'Investigation Refreshed' },
  { value: 'RESOLUTION_APPROVED', label: 'Resolution Approved' },
  { value: 'RESOLUTION_MODIFIED', label: 'Resolution Modified' },
  { value: 'FINDING_REJECTED', label: 'Finding Rejected' },
  { value: 'HUMAN_ESCALATED', label: 'Escalated' },
  { value: 'MANUAL_RESOLUTION', label: 'Manually Resolved' },
  { value: 'EXCEPTION_RESOLVED', label: 'Exception Closed' },
  { value: 'EXCEPTION_CREATED', label: 'Exception Created' },
  { value: 'RUN_COMPLETED', label: 'Run Completed' },
]

// ─── Main page ────────────────────────────────────────────────────────────────

export function AuditTrail() {
  const [scope, setScope] = useState<Scope>('human_ai')
  const [eventFilter, setEventFilter] = useState<AuditEventType | ''>('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)

  // Fetch with server-side scope + search, paginated in backend
  const { data: events, isLoading, error } = useAuditTrail({
    scope,
    event_type: eventFilter || undefined,
    search: search || undefined,
    page,
    page_size: PAGE_SIZE,
  })

  // We also fetch total count via a separate params query to know total pages
  // The backend returns X-Total-Count header but TanStack Query doesn't expose headers.
  // Instead: fetch with large page_size to know total, then slice.
  // Simple approach: total comes from last-page fetch context.
  // For the demo scope: use a secondary count query with page_size=1 isn't efficient.
  // Best approach: use the response header approach via a custom fetcher.
  // For now: total is derived from the full dataset via a no-pagination fetch when needed.
  // We'll use the existing useAuditTrail for display (25/page) and a secondary for count.
  const { data: allForCount } = useAuditTrail({
    scope,
    event_type: eventFilter || undefined,
    search: search || undefined,
    page: 1,
    page_size: 5000,
  })
  const total = allForCount?.length ?? 0

  const hasFilters = !!(eventFilter || search)

  const handleScopeChange = (s: Scope) => {
    setScope(s)
    setPage(1)
  }

  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-spot-navy">Audit Trail</h1>
        <p className="text-sm text-gray-500 mt-1">
          Append-only record of all Spot and human decisions — immutable once written
        </p>
      </div>

      {/* Scope selector tabs */}
      <div className="flex flex-wrap gap-1 mb-5 border-b border-gray-200 pb-0">
        {SCOPE_OPTIONS.map((o) => (
          <button
            key={o.value}
            onClick={() => handleScopeChange(o.value)}
            className={`px-4 py-2 text-sm font-medium rounded-t-md transition-colors border border-b-0 -mb-px ${
              scope === o.value
                ? 'bg-white border-gray-200 text-spot-navy'
                : 'bg-transparent border-transparent text-gray-500 hover:text-spot-navy hover:border-gray-100'
            }`}
          >
            {o.label}
          </button>
        ))}
      </div>

      {/* Search + event filter row */}
      <div className="flex flex-wrap items-center gap-3 mb-5">
        {/* Search */}
        <div className="relative min-w-[200px] flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={14} />
          <input
            type="text"
            placeholder="Search by reference, description..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1) }}
            className="w-full rounded-md border border-spot-slate/60 bg-white pl-9 pr-3 py-2 text-sm text-gray-700 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
          />
        </div>

        {/* Event type filter */}
        <select
          value={eventFilter}
          onChange={(e) => { setEventFilter(e.target.value as AuditEventType | ''); setPage(1) }}
          className="rounded-md border border-spot-slate/60 bg-white px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
        >
          {EVENT_TYPE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>

        {/* Clear */}
        {hasFilters && (
          <button
            onClick={() => { setEventFilter(''); setSearch(''); setPage(1) }}
            className="flex items-center gap-1 text-xs text-gray-500 hover:text-spot-navy"
          >
            <X size={12} /> Clear filters
          </button>
        )}

        {/* Count */}
        {total > 0 && (
          <span className="text-sm text-gray-500 ml-auto">
            {total.toLocaleString()} event{total !== 1 ? 's' : ''}
          </span>
        )}
      </div>

      {/* Actor legend */}
      <div className="flex flex-wrap items-center gap-3 mb-4 text-xs text-gray-500">
        <span className="flex items-center gap-1"><Bot size={12} className="text-spot-blue" /> Spot AI</span>
        <span className="flex items-center gap-1"><User size={12} className="text-spot-navy" /> Accountant</span>
        <span className="flex items-center gap-1"><Cpu size={12} className="text-gray-400" /> System</span>
        {scope === 'human_ai' && (
          <span className="ml-2 text-gray-400">
            Showing Human + Spot AI activity — select "All Activity" to include system events.
          </span>
        )}
      </div>

      {/* Content */}
      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="animate-spin text-spot-blue" size={28} />
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
          <AlertTriangle className="mx-auto mb-2 text-red-500" size={20} />
          <p className="text-sm text-red-700">Failed to load audit trail.</p>
        </div>
      ) : !events || events.length === 0 ? (
        <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
          <Clock className="mx-auto mb-3 text-spot-slate" size={32} />
          <p className="text-sm font-medium text-gray-600">
            {hasFilters ? 'No events match your filters.' : `No ${scope === 'human_ai' ? 'Human + Spot AI' : scope} events yet.`}
          </p>
          {!hasFilters && scope === 'human_ai' && (
            <p className="text-xs text-gray-400 mt-1">
              AI investigations and human decisions will appear here. System events are available under "All Activity".
            </p>
          )}
        </div>
      ) : (
        <div>
          <div className="space-y-2">
            {events.map((entry) => (
              <AuditRow key={entry.id} entry={entry} />
            ))}
          </div>
          <div className="mt-3">
            <Pagination page={page} total={total} onPage={(p) => { setPage(p); window.scrollTo(0, 0) }} />
          </div>
        </div>
      )}

      <div className="mt-4 rounded-lg border border-spot-slate/40 bg-white p-4">
        <p className="text-xs text-gray-500">
          <strong>Audit integrity:</strong> Events are append-only and cannot be edited or deleted. This log provides a complete,
          tamper-evident record of all system and human decisions for compliance and accounting controls.
        </p>
      </div>
    </div>
  )
}
