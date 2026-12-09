/**
 * SpotFinding — Phase 3 AI investigation result panel.
 *
 * Renders:
 *   - "Investigate with Spot" button (before investigation)
 *   - Loading state with branded GIF (during investigation)
 *   - Spot's Finding card (after investigation)
 *
 * Never invokes Granite from page load — only on user click.
 * Shows MockDataBanner when is_mock=true.
 */
import { useState } from 'react'
import {
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  ShieldAlert,
  Loader2,
  ChevronDown,
  ChevronUp,
  FlaskConical,
  ArrowRight,
} from 'lucide-react'
import type { InvestigationResult, RootCause, Transaction } from '@/types/api'
import { formatCurrency, formatDate } from '@/lib/utils'

// ─── constants ───────────────────────────────────────────────────────────────

const ROOT_CAUSE_LABELS: Record<RootCause, string> = {
  DUPLICATE: 'Duplicate Transaction',
  MISSING_GL: 'Missing GL Entry',
  TIMING_DIFFERENCE: 'Timing Difference',
  PROCESSOR_FEE: 'Processor Fee',
  ACCOUNT_MISCODING: 'Account Miscoding',
  OTHER: 'Other',
  INSUFFICIENT_EVIDENCE: 'Insufficient Evidence',
}

// ─── sub-components ───────────────────────────────────────────────────────────

function ConfidenceMeter({ value }: { value: number }) {
  const pct = Math.round(value * 100)
  const color =
    pct >= 80 ? 'bg-emerald-500' : pct >= 50 ? 'bg-amber-400' : 'bg-red-500'
  const label =
    pct >= 80 ? 'High' : pct >= 50 ? 'Moderate' : 'Low'
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-gray-500">Confidence</span>
        <span className="font-semibold text-gray-800">{pct}% — {label}</span>
      </div>
      <div className="h-1.5 w-full rounded-full bg-gray-100 overflow-hidden">
        <div className={`h-full rounded-full transition-all ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

function MathValidationBadge({ validated, notes }: { validated: boolean; notes: string | null }) {
  const [expanded, setExpanded] = useState(false)
  return (
    <div className="rounded-md border border-gray-100 bg-gray-50 px-3 py-2">
      <div
        className="flex items-center justify-between cursor-pointer select-none"
        onClick={() => notes && setExpanded((v) => !v)}
      >
        <div className="flex items-center gap-1.5">
          {validated ? (
            <CheckCircle2 size={13} className="text-emerald-600 shrink-0" />
          ) : (
            <AlertTriangle size={13} className="text-amber-500 shrink-0" />
          )}
          <span className="text-xs font-medium text-gray-700">
            Deterministic Validation: {validated ? 'Passed' : 'Not fully verified'}
          </span>
        </div>
        {notes && (
          expanded ? <ChevronUp size={12} className="text-gray-400" /> : <ChevronDown size={12} className="text-gray-400" />
        )}
      </div>
      {expanded && notes && (
        <p className="mt-2 text-xs text-gray-500 leading-relaxed">{notes}</p>
      )}
    </div>
  )
}

function ReviewRequiredBadge({ required }: { required: boolean }) {
  if (!required) return null
  return (
    <div className="flex items-center gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-3 py-2">
      <ShieldAlert size={13} className="text-amber-600 shrink-0" />
      <span className="text-xs font-medium text-amber-800">
        Human review required before this exception can proceed.
      </span>
    </div>
  )
}

function MockDataBanner() {
  return (
    <div className="flex items-center gap-1.5 rounded-md border border-purple-200 bg-purple-50 px-3 py-2">
      <FlaskConical size={13} className="text-purple-600 shrink-0" />
      <span className="text-xs text-purple-700">
        <strong>Mock result</strong> — This investigation was produced by MockAIClient, not live IBM Granite.
        Set <code className="font-mono text-xs">SPOT_AI_PROVIDER=watsonx</code> to use live AI.
      </span>
    </div>
  )
}

// ─── loading state ────────────────────────────────────────────────────────────

function InvestigatingState() {
  return (
    <div className="rounded-lg border border-spot-blue/30 bg-spot-blue/5 p-6">
      <div className="flex flex-col items-center gap-4 text-center">
        <img
          src="/spot_loading_chase_second.gif"
          alt="Spot is investigating…"
          className="h-16 w-auto"
          onError={(e) => {
            // Fall back to spinner if GIF not served
            (e.target as HTMLImageElement).style.display = 'none'
          }}
        />
        <Loader2 className="animate-spin text-spot-blue hidden" size={28} />
        <div>
          <p className="text-sm font-semibold text-spot-navy">Spot is following the evidence…</p>
          <p className="text-xs text-gray-500 mt-1">Analyzing transactions with IBM Granite</p>
        </div>
      </div>
    </div>
  )
}

// ─── before investigation ─────────────────────────────────────────────────────

interface InvestigateButtonProps {
  onInvestigate: () => void
  disabled: boolean
}

function InvestigateButton({ onInvestigate, disabled }: InvestigateButtonProps) {
  return (
    <div className="rounded-lg border border-spot-blue/30 bg-spot-blue/5 p-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-spot-navy mb-1">Spot's AI Finding</h2>
          <p className="text-xs text-gray-500">
            Spot will analyze the deterministic evidence above with IBM Granite and produce a
            probable root cause, confidence score, and recommended action for your review.
          </p>
        </div>
        <button
          onClick={onInvestigate}
          disabled={disabled}
          className={`shrink-0 rounded-md px-4 py-2 text-sm font-medium text-white transition-colors
            ${disabled
              ? 'bg-spot-navy/40 cursor-not-allowed'
              : 'bg-spot-navy hover:bg-spot-navy/90 active:bg-spot-navy/80'
            }`}
        >
          Investigate with Spot
        </button>
      </div>
    </div>
  )
}

// ─── finding display ──────────────────────────────────────────────────────────

interface FindingProps {
  result: InvestigationResult
  onReInvestigate: () => void
  isLoading: boolean
  allTransactions: Transaction[]
}

function SpotFindingDisplay({ result, onReInvestigate, isLoading, allTransactions }: FindingProps) {
  const rootCauseLabel = ROOT_CAUSE_LABELS[result.root_cause] ?? result.root_cause
  const isInsufficient = result.insufficient_evidence

  return (
    <div className="rounded-lg border border-spot-navy/20 bg-white overflow-hidden">
      {/* Header */}
      <div className="border-b border-gray-200 px-5 py-3 bg-spot-navy/5 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-base">🔍</span>
          <h2 className="text-sm font-semibold text-spot-navy">Spot's Finding</h2>
          {result.is_mock && (
            <span className="rounded-full border border-purple-200 bg-purple-50 px-2 py-0.5 text-xs text-purple-700 font-medium ml-1">
              Mock
            </span>
          )}
        </div>
        <button
          onClick={onReInvestigate}
          disabled={isLoading}
          className="text-xs text-gray-400 hover:text-spot-navy underline underline-offset-2 disabled:opacity-40"
        >
          Re-investigate
        </button>
      </div>

      <div className="p-5 space-y-5">

        {/* Mock banner */}
        {result.is_mock && <MockDataBanner />}

        {/* Insufficient evidence alert */}
        {isInsufficient && (
          <div className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-3">
            <AlertCircle size={15} className="text-red-500 mt-0.5 shrink-0" />
            <p className="text-xs text-red-800">
              Spot could not establish a reliable explanation. This exception requires human review.
            </p>
          </div>
        )}

        {/* Root cause + confidence */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Likely Root Cause</p>
            <p className="text-base font-semibold text-spot-navy">{rootCauseLabel}</p>
          </div>
          <div>
            <ConfidenceMeter value={result.confidence} />
          </div>
        </div>

        {/* Summary */}
        <div>
          <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">What Spot Found</p>
          <p className="text-sm text-gray-800 leading-relaxed">{result.summary}</p>
        </div>

        {/* Explanation */}
        <div>
          <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Explanation</p>
          <p className="text-sm text-gray-700 leading-relaxed">{result.explanation}</p>
        </div>

        {/* Evidence Trail */}
        {result.evidence_ids_used.length > 0 && (
          <EvidenceTrail evidenceIds={result.evidence_ids_used} allTransactions={allTransactions} />
        )}

        {/* Recommended action */}
        <div>
          <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Recommended Action</p>
          <p className="text-sm font-medium text-gray-800">{result.recommended_action}</p>
        </div>

        {/* Proposed accounting treatment */}
        {result.proposed_accounting_treatment && (
          <div>
            <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Proposed Accounting Treatment</p>
            <p className="font-mono text-xs text-gray-700 bg-gray-50 rounded p-2.5 border border-gray-200">
              {result.proposed_accounting_treatment}
            </p>
          </div>
        )}

        {/* Validation status */}
        <MathValidationBadge
          validated={result.math_validated}
          notes={result.math_validation_notes}
        />

        {/* Human review requirement */}
        <ReviewRequiredBadge required={result.requires_human_review} />

        {/* Tagline */}
        <p className="text-xs text-gray-400 italic border-t border-gray-100 pt-3">
          Spot does the searching. You make the call.
        </p>

        {/* Metadata footer */}
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-400 border-t border-gray-100 pt-3">
          <span>Model: <span className="font-mono">{result.model_id}</span></span>
          <span>Prompt: <span className="font-mono">{result.prompt_version}</span></span>
          <span>Investigated: {new Date(result.investigated_at).toLocaleString()}</span>
        </div>

      </div>
    </div>
  )
}

// ─── Evidence Trail ───────────────────────────────────────────────────────────

const SOURCE_COLOR: Record<string, string> = {
  GL: 'bg-spot-navy/10 text-spot-navy',
  BANK: 'bg-emerald-100 text-emerald-800',
  AP: 'bg-amber-100 text-amber-800',
  PROCESSOR: 'bg-purple-100 text-purple-800',
}

function EvidenceTrail({
  evidenceIds,
  allTransactions,
}: {
  evidenceIds: string[]
  allTransactions: Transaction[]
}) {
  // Build lookup map from all available transactions
  const txnMap = new Map(allTransactions.map((t) => [t.id, t]))

  return (
    <div>
      <p className="text-xs text-gray-500 uppercase tracking-wide mb-2">Evidence Trail</p>
      <div className="rounded-md border border-spot-blue/20 overflow-hidden">
        {evidenceIds.map((eid, i) => {
          const txn = txnMap.get(eid)
          return (
            <div
              key={eid}
              className={`flex items-start gap-3 px-4 py-3 ${i < evidenceIds.length - 1 ? 'border-b border-gray-100' : ''}`}
            >
              {/* Step indicator */}
              <div className="flex flex-col items-center pt-0.5">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-spot-blue/20 text-xs font-medium text-spot-navy">
                  {i + 1}
                </span>
                {i < evidenceIds.length - 1 && (
                  <div className="mt-1 h-full w-px bg-spot-slate/40" />
                )}
              </div>

              {txn ? (
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2 mb-0.5">
                    <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${SOURCE_COLOR[txn.source] ?? 'bg-gray-100 text-gray-700'}`}>
                      {txn.source}
                    </span>
                    <span className="text-xs text-gray-500">{formatDate(txn.transaction_date)}</span>
                    {txn.reference && (
                      <span className="font-mono text-xs text-gray-400">{txn.reference}</span>
                    )}
                    <span className="ml-auto font-medium tabular-nums text-sm text-spot-navy">
                      {formatCurrency(txn.amount)}
                    </span>
                  </div>
                  <p className="text-xs text-gray-700 truncate">{txn.description}</p>
                  {txn.account_code && (
                    <p className="text-xs text-gray-400 mt-0.5">Account: {txn.account_code}</p>
                  )}
                </div>
              ) : (
                <div className="min-w-0 flex-1">
                  <p className="font-mono text-xs text-gray-500 truncate">{eid}</p>
                  <p className="text-xs text-gray-400">Transaction record not in current view</p>
                </div>
              )}

              {i < evidenceIds.length - 1 && (
                <ArrowRight size={12} className="text-spot-slate mt-1 shrink-0" />
              )}
            </div>
          )
        })}
      </div>
      <p className="text-xs text-gray-400 mt-1">
        Records cited by Spot · validated against deterministic Phase 2 evidence
      </p>
    </div>
  )
}

// ─── main export ─────────────────────────────────────────────────────────────

export type InvestigationPanelState = 'idle' | 'loading' | 'done' | 'error'

interface SpotFindingPanelProps {
  exceptionId: string
  existingResult: InvestigationResult | null
  onInvestigate: () => void
  isLoading: boolean
  error: Error | null
  /** All transactions available for the evidence trail lookup */
  allTransactions?: Transaction[]
  /**
   * When false (default), the standalone "Investigate with Spot" placeholder
   * button is suppressed. The ExceptionDetail Next Step panel replaces it.
   * Set to true only where no external CTA exists.
   */
  showPlaceholder?: boolean
}

export function SpotFindingPanel({
  existingResult,
  onInvestigate,
  isLoading,
  error,
  allTransactions = [],
  showPlaceholder = false,
}: SpotFindingPanelProps) {
  if (isLoading) {
    return <InvestigatingState />
  }

  if (existingResult) {
    return (
      <SpotFindingDisplay
        result={existingResult}
        onReInvestigate={onInvestigate}
        isLoading={isLoading}
        allTransactions={allTransactions}
      />
    )
  }

  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-5">
        <div className="flex items-start gap-2">
          <AlertCircle size={15} className="text-red-500 mt-0.5 shrink-0" />
          <div>
            <p className="text-sm font-semibold text-red-800 mb-1">Investigation failed</p>
            <p className="text-xs text-red-700">{error.message}</p>
            <button
              onClick={onInvestigate}
              className="mt-3 text-xs text-red-700 underline hover:text-red-900"
            >
              Try again
            </button>
          </div>
        </div>
      </div>
    )
  }

  // No investigation result, no loading, no error.
  // Only render the standalone placeholder if explicitly requested.
  if (!showPlaceholder) {
    return null
  }

  return (
    <InvestigateButton onInvestigate={onInvestigate} disabled={false} />
  )
}
