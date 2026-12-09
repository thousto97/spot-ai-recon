import { useParams, useNavigate } from 'react-router-dom'
import { useState } from 'react'
import { useException, useEvidenceBundle, useInvestigate, useResolve, useExceptionAuditTrail, useAccounts } from '@/api/queries'
import { MaterialityBadge } from '@/components/MaterialityBadge'
import { StatusBadge } from '@/components/StatusBadge'
import { SpotFindingPanel } from '@/components/SpotFinding'
import {
  formatCurrency,
  formatDate,
  formatDateTime,
  EXCEPTION_LABELS,
  STATUS_LABELS,
} from '@/lib/utils'
import {
  ArrowLeft,
  Loader2,
  AlertTriangle,
  CheckCircle2,
  FileSearch,
  User,
  CheckSquare,
  XCircle,
  ArrowUpCircle,
  MessageSquare,
  Clock,
  Bot,
} from 'lucide-react'
import type { Transaction, ResolutionAction, ResolutionType } from '@/types/api'

// ─── small helpers ────────────────────────────────────────────────────────────

const SOURCE_COLOR: Record<string, string> = {
  GL: 'bg-spot-navy/10 text-spot-navy',
  BANK: 'bg-emerald-100 text-emerald-800',
  AP: 'bg-amber-100 text-amber-800',
  PROCESSOR: 'bg-purple-100 text-purple-800',
}

function SourceBadge({ source }: { source: string }) {
  return (
    <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${SOURCE_COLOR[source] ?? 'bg-gray-100 text-gray-700'}`}>
      {source}
    </span>
  )
}

function TransactionTable({ transactions, caption }: { transactions: Transaction[]; caption: string }) {
  if (transactions.length === 0) return null
  return (
    <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
      <div className="border-b border-gray-200 px-5 py-3 bg-gray-50 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-700">{caption}</h3>
        <span className="text-xs text-gray-400">{transactions.length} record{transactions.length !== 1 ? 's' : ''}</span>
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
          {transactions.map((t) => (
            <tr key={t.id} className="border-b border-gray-50 hover:bg-gray-50">
              <td className="px-4 py-3"><SourceBadge source={t.source} /></td>
              <td className="px-4 py-3 text-gray-600">{formatDate(t.transaction_date)}</td>
              <td className="px-4 py-3 text-gray-800 max-w-xs truncate" title={t.description}>{t.description}</td>
              <td className="px-4 py-3 text-gray-500 font-mono text-xs">{t.reference ?? '—'}</td>
              <td className="px-4 py-3 text-right tabular-nums font-medium">{formatCurrency(t.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ─── Resolution action config ─────────────────────────────────────────────────

const ACTION_CONFIG: Record<ResolutionAction, {
  label: string
  icon: React.ReactNode
  buttonClass: string
  badgeClass: string
  description: string
}> = {
  APPROVED: {
    label: 'Approve',
    icon: <CheckSquare size={14} />,
    buttonClass: 'bg-green-600 hover:bg-green-700 text-white',
    badgeClass: 'bg-green-100 text-green-800',
    description: "Agree with Spot's finding and recommended action.",
  },
  MODIFIED: {
    label: 'Modify & Approve',
    icon: <MessageSquare size={14} />,
    buttonClass: 'bg-spot-navy hover:bg-spot-navy/90 text-white',
    badgeClass: 'bg-spot-navy/10 text-spot-navy',
    description: "Accept the resolution with modifications — document your changes.",
  },
  REJECTED: {
    label: 'Reject',
    icon: <XCircle size={14} />,
    buttonClass: 'bg-red-600 hover:bg-red-700 text-white',
    badgeClass: 'bg-red-100 text-red-800',
    description: "Reject Spot's finding. Provide your rationale.",
  },
  ESCALATED_BY_HUMAN: {
    label: 'Escalate',
    icon: <ArrowUpCircle size={14} />,
    buttonClass: 'bg-amber-500 hover:bg-amber-600 text-white',
    badgeClass: 'bg-amber-100 text-amber-800',
    description: 'Send to senior review. Provide reason for escalation.',
  },
  RESOLVED_MANUALLY: {
    label: 'Resolved Manually',
    icon: <CheckSquare size={14} />,
    buttonClass: 'bg-teal-600 hover:bg-teal-700 text-white',
    badgeClass: 'bg-teal-100 text-teal-800',
    description: 'Resolved by accountant review without AI investigation.',
  },
}

// AI-review actions (require InvestigationResult) — excludes RESOLVED_MANUALLY + ESCALATED_BY_HUMAN
const AI_REVIEW_ACTIONS: ResolutionAction[] = ['APPROVED', 'MODIFIED', 'REJECTED', 'ESCALATED_BY_HUMAN']

// ─── Resolution type config ───────────────────────────────────────────────────

const RESOLUTION_TYPE_OPTIONS: { value: ResolutionType; label: string; requiresAccounting: boolean }[] = [
  { value: 'NO_ADJUSTMENT_REQUIRED', label: 'No Adjustment Required',         requiresAccounting: false },
  { value: 'RECLASSIFICATION',       label: 'Reclassification / Miscoded Account', requiresAccounting: true },
  { value: 'TIMING_ITEM',            label: 'Timing Item',                    requiresAccounting: false },
  { value: 'DUPLICATE_CORRECTION',   label: 'Duplicate Correction',           requiresAccounting: false },
  { value: 'MISSING_ENTRY',          label: 'Missing Entry',                  requiresAccounting: false },
  { value: 'OTHER',                  label: 'Other',                          requiresAccounting: false },
]

// ─── Resolution form modal ────────────────────────────────────────────────────

interface ResolutionFormData {
  rationale: string
  summary: string
  accounting: string
  resolution_type: ResolutionType | null
  from_account_code: string | null
  to_account_code: string | null
  treatment_amount: string
  treatment_memo: string
}

interface ResolutionFormProps {
  action: ResolutionAction
  onConfirm: (data: ResolutionFormData) => void
  onCancel: () => void
  isLoading: boolean
  aiRecommendation: string | null
  aiAccounting: string | null
  defaultExposure?: string | null
}

function ResolutionForm({
  action,
  onConfirm,
  onCancel,
  isLoading,
  aiRecommendation,
  aiAccounting,
  defaultExposure,
}: ResolutionFormProps) {
  const cfg = ACTION_CONFIG[action]
  const { data: accounts = [] } = useAccounts()

  const [rationale, setRationale] = useState('')
  const [summary, setSummary] = useState(aiRecommendation ?? '')
  const [accounting, setAccounting] = useState(aiAccounting ?? '')
  const [resolutionType, setResolutionType] = useState<ResolutionType | null>(null)
  const [fromAccount, setFromAccount] = useState('')
  const [toAccount, setToAccount] = useState('')
  const [treatmentAmount, setTreatmentAmount] = useState(defaultExposure ? String(parseFloat(defaultExposure).toFixed(2)) : '')
  const [treatmentMemo, setTreatmentMemo] = useState('')

  const isReclassification = resolutionType === 'RECLASSIFICATION'
  const sameAccount = isReclassification && fromAccount && toAccount && fromAccount === toAccount

  // Derive proposed JE text from reclassification fields
  const derivedJE = isReclassification && fromAccount && toAccount && treatmentAmount
    ? `Dr ${toAccount}  $${treatmentAmount}\nCr ${fromAccount}  $${treatmentAmount}`
    : ''

  // If reclassification with valid fields, the derived JE overwrites the accounting field
  const effectiveAccounting = isReclassification && derivedJE ? derivedJE : accounting

  const canSubmit =
    rationale.trim().length > 5 &&
    summary.trim().length > 0 &&
    !sameAccount &&
    // For reclassification: require from+to+amount (even if no manual JE text)
    !(isReclassification && (!fromAccount || !toAccount || !treatmentAmount))

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 overflow-y-auto py-6">
      <div className="bg-white rounded-xl shadow-xl max-w-xl w-full mx-4 overflow-hidden">
        {/* Header */}
        <div className="bg-gray-50 border-b border-gray-200 px-6 py-4 flex items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${cfg.badgeClass}`}>
            {cfg.icon} {cfg.label}
          </span>
          <span className="text-xs text-gray-400 ml-1">{cfg.description}</span>
        </div>

        <div className="p-6 space-y-4 max-h-[70vh] overflow-y-auto">
          {/* Rationale */}
          <div>
            <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wide mb-1">
              Your Rationale <span className="text-red-500">*</span>
            </label>
            <textarea
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-spot-blue/50 resize-none"
              rows={3}
              placeholder="Explain your decision..."
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              autoFocus
            />
            {rationale.length > 0 && rationale.trim().length <= 5 && (
              <p className="text-xs text-red-500 mt-1">Please provide a more detailed rationale.</p>
            )}
          </div>

          {/* Resolution summary */}
          <div>
            <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wide mb-1">
              Resolution Summary <span className="text-red-500">*</span>
              {aiRecommendation && (
                <span className="ml-1 font-normal text-gray-400 normal-case">(pre-filled from Spot)</span>
              )}
            </label>
            <textarea
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-spot-blue/50 resize-none"
              rows={3}
              placeholder="Final resolution description..."
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
            />
          </div>

          {/* Resolution Type */}
          <div>
            <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wide mb-1">
              Resolution Type
              <span className="ml-1 font-normal text-gray-400 normal-case">(optional)</span>
            </label>
            <select
              value={resolutionType ?? ''}
              onChange={(e) => {
                const v = e.target.value as ResolutionType | ''
                setResolutionType(v || null)
                // Reset reclassification fields when switching away
                if (v !== 'RECLASSIFICATION') {
                  setFromAccount('')
                  setToAccount('')
                }
              }}
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
            >
              <option value="">— Select resolution type —</option>
              {RESOLUTION_TYPE_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </div>

          {/* ── Reclassification fields ── */}
          {isReclassification && (
            <div className="rounded-lg border border-teal-200 bg-teal-50 p-4 space-y-3">
              <p className="text-xs font-semibold text-teal-800 uppercase tracking-wide">Reclassification Details</p>
              <p className="text-xs text-teal-700">
                Select the source and destination accounts from your loaded financial data.
                This documents the intended treatment — it does not modify source transactions or post to any ERP.
              </p>

              {/* From Account */}
              <div>
                <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wide mb-1">
                  From Account <span className="text-red-500">*</span>
                </label>
                <select
                  value={fromAccount}
                  onChange={(e) => setFromAccount(e.target.value)}
                  className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
                >
                  <option value="">— Select account —</option>
                  {accounts.map((a) => (
                    <option key={`from-${a.source}-${a.code}`} value={a.code}>{a.label}</option>
                  ))}
                </select>
              </div>

              {/* To Account */}
              <div>
                <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wide mb-1">
                  To Account <span className="text-red-500">*</span>
                </label>
                <select
                  value={toAccount}
                  onChange={(e) => setToAccount(e.target.value)}
                  className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
                >
                  <option value="">— Select account —</option>
                  {accounts.map((a) => (
                    <option key={`to-${a.source}-${a.code}`} value={a.code}>{a.label}</option>
                  ))}
                </select>
                {sameAccount && (
                  <p className="text-xs text-red-500 mt-1">From Account and To Account must be different.</p>
                )}
              </div>

              {/* Amount */}
              <div>
                <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wide mb-1">
                  Amount <span className="text-red-500">*</span>
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  placeholder="0.00"
                  value={treatmentAmount}
                  onChange={(e) => setTreatmentAmount(e.target.value)}
                  className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-700 font-mono focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
                />
              </div>

              {/* Memo */}
              <div>
                <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wide mb-1">
                  Memo
                  <span className="ml-1 font-normal text-gray-400 normal-case">(optional)</span>
                </label>
                <input
                  type="text"
                  placeholder="Description for the reclassification..."
                  value={treatmentMemo}
                  onChange={(e) => setTreatmentMemo(e.target.value)}
                  className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-spot-blue/50"
                />
              </div>

              {/* Derived JE preview */}
              {derivedJE && (
                <div className="rounded-md border border-teal-200 bg-white p-3">
                  <p className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-1">Proposed Journal Entry</p>
                  <pre className="text-xs font-mono text-gray-700 whitespace-pre">{derivedJE}</pre>
                  <p className="text-xs text-teal-700 mt-1">Derived from your selections — balanced entry · for downstream export only.</p>
                </div>
              )}
            </div>
          )}

          {/* Free-text accounting treatment — shown for non-reclassification types that may need a JE */}
          {!isReclassification && (
            <div>
              <label className="block text-xs font-semibold text-gray-700 uppercase tracking-wide mb-1">
                Final Accounting Treatment
                <span className="ml-1 font-normal text-gray-400 normal-case">(optional)</span>
              </label>
              <textarea
                className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-spot-blue/50 resize-none font-mono"
                rows={3}
                placeholder="Dr / Cr journal entry lines, or leave blank..."
                value={accounting}
                onChange={(e) => setAccounting(e.target.value)}
              />
            </div>
          )}
        </div>

        {/* No-ERP-posting disclosure */}
        <div className="mx-6 mb-2 rounded-md border border-gray-100 bg-gray-50 px-3 py-2">
          <p className="text-xs text-gray-500">
            {action === 'ESCALATED_BY_HUMAN'
              ? 'This records your decision and routes the exception for further review. It does not post an entry to an ERP or modify any financial data.'
              : 'This records your decision and marks the exception resolved. It does not post an entry to an ERP or modify any financial data. Approved treatments are available for export only.'}
          </p>
        </div>

        {/* Footer */}
        <div className="border-t border-gray-200 px-6 py-4 flex justify-end gap-3">
          <button
            onClick={onCancel}
            disabled={isLoading}
            className="rounded-md border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            onClick={() => onConfirm({
              rationale,
              summary,
              accounting: effectiveAccounting,
              resolution_type: resolutionType,
              from_account_code: fromAccount || null,
              to_account_code: toAccount || null,
              treatment_amount: treatmentAmount || '',
              treatment_memo: treatmentMemo || '',
            })}
            disabled={!canSubmit || isLoading}
            className={`flex items-center gap-2 rounded-md px-4 py-2 text-sm font-medium disabled:opacity-50 ${cfg.buttonClass}`}
          >
            {isLoading ? <Loader2 className="animate-spin" size={14} /> : cfg.icon}
            Confirm {cfg.label}
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── main component ───────────────────────────────────────────────────────────

export function ExceptionDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { data: exc, isLoading, error } = useException(id ?? '')
  const { data: evidence, isLoading: evidenceLoading } = useEvidenceBundle(id ?? '')
  const { data: auditEvents } = useExceptionAuditTrail(id ?? '')

  // Investigation mutation — only fires on explicit user click
  const investigate = useInvestigate(id ?? '')
  const resolve = useResolve(id ?? '')

  const [pendingAction, setPendingAction] = useState<ResolutionAction | null>(null)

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

  const hasEvidence = !evidenceLoading && !!evidence
  const hasRelated = exc.related_transactions.length > 0

  // The investigation result comes either from the detail response (already investigated)
  // or from the mutation result (just investigated in this session)
  const investigationResult = investigate.data ?? exc.investigation ?? null
  const resolution = exc.resolution ?? null
  const isResolved = exc.status === 'RESOLVED'
  const canResolve = !!investigationResult && !isResolved

  const handleConfirmResolution = (data: {
    rationale: string
    summary: string
    accounting: string
    resolution_type: ResolutionType | null
    from_account_code: string | null
    to_account_code: string | null
    treatment_amount: string
    treatment_memo: string
  }) => {
    if (!pendingAction) return
    resolve.mutate(
      {
        action: pendingAction,
        rationale: data.rationale,
        final_resolution_summary: data.summary,
        final_accounting_treatment: data.accounting || null,
        resolution_type: data.resolution_type,
        from_account_code: data.from_account_code,
        to_account_code: data.to_account_code,
        treatment_amount: data.treatment_amount || null,
        treatment_memo: data.treatment_memo || null,
      },
      {
        onSuccess: () => setPendingAction(null),
      }
    )
  }

  return (
    <div className="p-8 max-w-4xl space-y-6">

      {/* ── Back ── */}
      <button
        onClick={() => navigate(-1)}
        className="flex items-center gap-1 text-sm text-gray-500 hover:text-spot-navy"
      >
        <ArrowLeft size={14} /> Back to Spotlight
      </button>

      {/* ── Header ── */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-xl font-semibold text-spot-navy">Exception Detail</h1>
          <p className="text-xs text-gray-400 mt-1 font-mono">{exc.id}</p>
        </div>
        <div className="flex gap-2">
          <MaterialityBadge value={exc.materiality} />
          <StatusBadge value={exc.status} />
        </div>
      </div>

      {/* ── Summary card ── */}
      <div className="rounded-lg border border-gray-200 bg-white p-5">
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
            <p className="text-sm text-gray-600">{formatDateTime(exc.created_at)}</p>
          </div>
        </div>
      </div>

      {/* ── Deterministic Evidence Panel ── */}
      <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
        <div className="border-b border-gray-200 px-5 py-3 bg-gray-50 flex items-center gap-2">
          <FileSearch size={15} className="text-spot-navy" />
          <h2 className="text-sm font-semibold text-gray-700">Deterministic Evidence</h2>
          <span className="ml-auto text-xs text-gray-400">Rule-based classification — no AI output</span>
        </div>

        {evidenceLoading && (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="animate-spin text-spot-blue" size={20} />
          </div>
        )}

        {hasEvidence && (
          <div className="p-5 space-y-5">

            {/* Classification method */}
            <div className="flex items-start gap-3 rounded-md border border-emerald-200 bg-emerald-50 p-3">
              <CheckCircle2 size={16} className="text-emerald-600 mt-0.5 shrink-0" />
              <div>
                <p className="text-xs font-semibold text-emerald-800 uppercase tracking-wide mb-0.5">
                  Classification Method
                </p>
                <p className="text-sm text-emerald-900">{evidence.classification_method}</p>
              </div>
            </div>

            {/* Context grid */}
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4 text-sm">
              <div>
                <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Sources</p>
                <div className="flex flex-wrap gap-1">
                  {evidence.source_systems.map((s) => (
                    <SourceBadge key={s} source={s} />
                  ))}
                </div>
              </div>
              {evidence.date_range && (
                <div>
                  <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Date Range</p>
                  <p className="text-gray-700">
                    {formatDate(evidence.date_range.earliest)}
                    {evidence.date_range.earliest !== evidence.date_range.latest && (
                      <> → {formatDate(evidence.date_range.latest)}</>
                    )}
                  </p>
                </div>
              )}
              {evidence.references.length > 0 && (
                <div>
                  <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Reference(s)</p>
                  <div className="space-y-0.5">
                    {evidence.references.map((r) => (
                      <p key={r} className="font-mono text-xs text-gray-700 truncate">{r}</p>
                    ))}
                  </div>
                </div>
              )}
              {evidence.entities.length > 0 && (
                <div>
                  <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Entity</p>
                  <div className="space-y-0.5">
                    {evidence.entities.map((e) => (
                      <p key={e} className="text-xs text-gray-700">{e}</p>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Arithmetic facts */}
            {evidence.arithmetic_facts.length > 0 && (
              <div>
                <p className="text-xs text-gray-500 uppercase tracking-wide mb-2">Arithmetic Facts</p>
                <div className="rounded-md border border-gray-100 divide-y divide-gray-100">
                  {evidence.arithmetic_facts.map((f, i) => (
                    <div key={i} className="flex items-center justify-between px-4 py-2.5">
                      <div>
                        <span className="text-sm font-medium text-gray-800">{f.label}</span>
                        {f.note && (
                          <span className="ml-2 text-xs text-gray-400">{f.note}</span>
                        )}
                      </div>
                      <span className="font-mono text-sm text-spot-navy font-semibold">{f.value}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* ── Next Step (pre-investigation only) ── */}
      {!isResolved && !investigationResult && (
        <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
          <div className="border-b border-gray-200 px-5 py-3 bg-gray-50 flex items-center gap-2">
            <User size={15} className="text-spot-navy" />
            <h2 className="text-sm font-semibold text-gray-700">Next Step</h2>
          </div>
          <div className="p-5 grid grid-cols-1 gap-4 md:grid-cols-2">
            {/* Path A — Resolve Manually */}
            <div className="rounded-lg border border-teal-200 bg-teal-50 p-4 flex flex-col gap-3">
              <div>
                <p className="text-sm font-semibold text-teal-800">Already know how to resolve this?</p>
                <p className="text-xs text-teal-700 mt-1">
                  Document your determination directly — no AI investigation required.
                </p>
              </div>
              <button
                onClick={() => setPendingAction('RESOLVED_MANUALLY')}
                className="self-start flex items-center gap-1.5 rounded-md bg-teal-600 hover:bg-teal-700 px-3 py-2 text-sm font-medium text-white transition-colors"
              >
                <CheckSquare size={14} />
                Resolve Manually
              </button>
            </div>

            {/* Path B — Investigate with Spot */}
            <div className="rounded-lg border border-spot-blue/30 bg-spot-cream p-4 flex flex-col gap-3">
              <div>
                <p className="text-sm font-semibold text-spot-navy">Need help investigating?</p>
                <p className="text-xs text-gray-600 mt-1">
                  Let Spot analyze the evidence and suggest a resolution. You retain full control.
                </p>
              </div>
              <button
                onClick={() => investigate.mutate({ force: false })}
                disabled={investigate.isPending}
                className="self-start flex items-center gap-1.5 rounded-md bg-spot-blue hover:bg-spot-blue/90 px-3 py-2 text-sm font-medium text-white transition-colors disabled:opacity-60"
              >
                {investigate.isPending ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <Bot size={14} />
                )}
                Investigate with Spot
              </button>
            </div>
          </div>

          {resolve.isError && (
            <div className="mx-5 mb-4 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-3">
              <AlertTriangle size={14} className="text-red-500 mt-0.5 shrink-0" />
              <p className="text-sm text-red-700">{resolve.error.message}</p>
            </div>
          )}
        </div>
      )}

      {/* ── Spot's AI Finding (Phase 3) ── */}
      <SpotFindingPanel
        exceptionId={exc.id}
        existingResult={investigationResult}
        onInvestigate={() => investigate.mutate({ force: !!investigationResult })}
        isLoading={investigate.isPending}
        error={investigate.error}
        allTransactions={[...exc.transactions, ...exc.related_transactions]}
      />

      {/* ── Human Review Panel ── */}
      {!isResolved && canResolve && (
        <div className="rounded-lg border border-gray-300 bg-white overflow-hidden">
          <div className="border-b border-gray-200 px-5 py-3 bg-gray-50 flex items-center gap-2">
            <User size={15} className="text-spot-navy" />
            <h2 className="text-sm font-semibold text-gray-700">Human Review</h2>
            <span className="ml-auto text-xs text-gray-400">
              Your decision is required — Spot cannot resolve exceptions
            </span>
          </div>

          <div className="p-5">
            <p className="text-sm text-gray-600 mb-4">
              Review Spot's finding above and choose an action. All decisions are logged to the audit trail.
            </p>

            {resolve.isError && (
              <div className="mb-4 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-3">
                <AlertTriangle size={14} className="text-red-500 mt-0.5 shrink-0" />
                <p className="text-sm text-red-700">{resolve.error.message}</p>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {(Object.entries(ACTION_CONFIG) as [ResolutionAction, typeof ACTION_CONFIG[ResolutionAction]][])
                .filter(([action]) => AI_REVIEW_ACTIONS.includes(action))
                .map(
                ([action, cfg]) => (
                  <button
                    key={action}
                    onClick={() => setPendingAction(action)}
                    className={`flex items-center justify-center gap-1.5 rounded-md px-3 py-2.5 text-sm font-medium transition-opacity ${cfg.buttonClass}`}
                  >
                    {cfg.icon}
                    {cfg.label}
                  </button>
                )
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── Resolution Summary (post-resolution) ── */}
      {resolution && (
        <div className="rounded-lg border border-green-200 bg-green-50 overflow-hidden">
          <div className="border-b border-green-200 px-5 py-3 bg-green-100 flex items-center gap-2">
            <CheckCircle2 size={15} className="text-green-700" />
            <h2 className="text-sm font-semibold text-green-800">Resolution</h2>
            <span className={`ml-2 inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ${ACTION_CONFIG[resolution.action]?.badgeClass ?? 'bg-green-200 text-green-800'}`}>
              {ACTION_CONFIG[resolution.action]?.label ?? resolution.action}
            </span>
            <span className="ml-auto text-xs text-green-700">{formatDateTime(resolution.resolved_at)}</span>
          </div>

          <div className="p-5 space-y-4">
            {/* Actor + status + resolution type */}
            <div className="flex flex-wrap gap-4 text-sm">
              <div>
                <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Reviewed by</p>
                <p className="font-medium text-gray-800">{resolution.actor}</p>
              </div>
              <div>
                <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Status Change</p>
                <p className="text-gray-700">
                  <span className="font-mono text-xs">{STATUS_LABELS[resolution.previous_status] ?? resolution.previous_status}</span>
                  {' → '}
                  <span className="font-mono text-xs font-semibold">{STATUS_LABELS[resolution.resulting_status] ?? resolution.resulting_status}</span>
                </p>
              </div>
              {resolution.resolution_type && (
                <div>
                  <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Resolution Type</p>
                  <p className="font-medium text-gray-800">
                    {RESOLUTION_TYPE_OPTIONS.find((o) => o.value === resolution.resolution_type)?.label ?? resolution.resolution_type}
                  </p>
                </div>
              )}
              {resolution.ai_confidence_snapshot !== null && (
                <div>
                  <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Spot Confidence at Review</p>
                  <p className="font-medium text-gray-800">{((resolution.ai_confidence_snapshot ?? 0) * 100).toFixed(0)}%</p>
                </div>
              )}
            </div>

            {/* Rationale */}
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Accountant Rationale</p>
              <p className="text-sm text-gray-800 rounded-md bg-white border border-green-200 px-3 py-2">{resolution.rationale}</p>
            </div>

            {/* Final resolution summary */}
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Final Resolution</p>
              <p className="text-sm text-gray-800 rounded-md bg-white border border-green-200 px-3 py-2">{resolution.final_resolution_summary}</p>
            </div>

            {/* Structured reclassification treatment */}
            {resolution.resolution_type === 'RECLASSIFICATION' && resolution.from_account_code && resolution.to_account_code && (
              <div className="rounded-md border border-teal-200 bg-teal-50 p-4">
                <p className="text-xs font-semibold text-teal-800 uppercase tracking-wide mb-3">Reclassification Treatment</p>
                <div className="grid grid-cols-2 gap-4 mb-3">
                  <div>
                    <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">From Account</p>
                    <p className="font-mono text-sm font-medium text-gray-800">{resolution.from_account_code}</p>
                  </div>
                  <div>
                    <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">To Account</p>
                    <p className="font-mono text-sm font-medium text-gray-800">{resolution.to_account_code}</p>
                  </div>
                  {resolution.treatment_amount && (
                    <div>
                      <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Amount</p>
                      <p className="font-mono text-sm font-medium text-gray-800">{formatCurrency(resolution.treatment_amount)}</p>
                    </div>
                  )}
                  {resolution.treatment_memo && (
                    <div>
                      <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Memo</p>
                      <p className="text-sm text-gray-700">{resolution.treatment_memo}</p>
                    </div>
                  )}
                </div>
                <p className="text-xs text-teal-700">
                  Approved for downstream posting. Source transactions are unchanged — this treatment is for export only.
                </p>
              </div>
            )}

            {/* Accounting treatment (free-text or derived JE) */}
            {resolution.final_accounting_treatment && (
              <div>
                <p className="text-xs text-gray-500 uppercase tracking-wide mb-1 flex items-center gap-1">
                  Accounting Treatment
                  {resolution.je_validated && (
                    <span className="ml-1 inline-flex items-center gap-0.5 rounded bg-green-200 text-green-800 px-1.5 py-0.5 text-xs font-medium">
                      <CheckCircle2 size={10} /> JE Balanced
                    </span>
                  )}
                </p>
                <pre className="text-xs text-gray-800 font-mono bg-white border border-green-200 rounded-md px-3 py-2 whitespace-pre-wrap">
                  {resolution.final_accounting_treatment}
                </pre>
                {resolution.je_validation_notes && (
                  <p className="text-xs text-gray-400 mt-1">{resolution.je_validation_notes}</p>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Spot cannot resolve — prompt if investigation exists but status prevents action ── */}
      {!isResolved && !canResolve && investigationResult && exc.status === 'ESCALATED' && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 flex items-start gap-3">
          <ArrowUpCircle size={16} className="text-amber-600 mt-0.5 shrink-0" />
          <div>
            <p className="text-sm font-medium text-amber-800">Escalated for Senior Review</p>
            <p className="text-xs text-amber-700 mt-0.5">
              This exception has been escalated. A senior reviewer must resolve it.
            </p>
          </div>
        </div>
      )}

      {/* ── Source Transactions ── */}
      <TransactionTable
        transactions={exc.transactions}
        caption={`Source Transactions — ${EXCEPTION_LABELS[exc.preliminary_type]}`}
      />

      {/* ── Related Evidence ── */}
      {hasRelated && (
        <TransactionTable
          transactions={exc.related_transactions}
          caption="Related Evidence"
        />
      )}

      {/* ── Exception Audit Log ── */}
      {auditEvents && auditEvents.length > 0 && (
        <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
          <div className="border-b border-gray-200 px-5 py-3 bg-gray-50 flex items-center gap-2">
            <Clock size={15} className="text-gray-500" />
            <h2 className="text-sm font-semibold text-gray-700">Activity Log</h2>
            <span className="ml-auto text-xs text-gray-400">{auditEvents.length} event{auditEvents.length !== 1 ? 's' : ''}</span>
          </div>
          <div className="divide-y divide-gray-50">
            {auditEvents.map((evt) => (
              <div key={evt.id} className="flex items-start gap-3 px-5 py-3">
                <div className="mt-0.5 w-1.5 h-1.5 rounded-full bg-spot-blue shrink-0 mt-2" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-gray-800">{evt.summary}</p>
                  <p className="text-xs text-gray-400 mt-0.5">
                    {evt.actor} · {formatDateTime(evt.occurred_at)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Resolution form modal ── */}
      {pendingAction && (
        <ResolutionForm
          action={pendingAction}
          onConfirm={handleConfirmResolution}
          onCancel={() => { setPendingAction(null); resolve.reset() }}
          isLoading={resolve.isPending}
          aiRecommendation={investigationResult?.recommended_action ?? null}
          aiAccounting={investigationResult?.proposed_accounting_treatment ?? null}
          defaultExposure={exc.total_exposure}
        />
      )}

    </div>
  )
}
