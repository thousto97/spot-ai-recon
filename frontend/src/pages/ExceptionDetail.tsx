import { useParams, useNavigate } from 'react-router-dom'
import { useException, useEvidenceBundle } from '@/api/queries'
import { MaterialityBadge } from '@/components/MaterialityBadge'
import { StatusBadge } from '@/components/StatusBadge'
import {
  formatCurrency,
  formatDate,
  formatDateTime,
  SOURCE_LABELS,
  EXCEPTION_LABELS,
} from '@/lib/utils'
import { ArrowLeft, Loader2, AlertTriangle, CheckCircle2, Sparkles, FileSearch } from 'lucide-react'
import type { Transaction } from '@/types/api'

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

// ─── main component ───────────────────────────────────────────────────────────

export function ExceptionDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { data: exc, isLoading, error } = useException(id ?? '')
  const { data: evidence, isLoading: evidenceLoading } = useEvidenceBundle(id ?? '')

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

      {/* ── AI Investigation placeholder ── */}
      <div className="rounded-lg border border-spot-blue/30 bg-spot-blue/5 p-5">
        <div className="flex items-center gap-2 mb-2">
          <Sparkles size={15} className="text-spot-blue" />
          <h2 className="text-sm font-semibold text-spot-navy">Spot's AI Finding</h2>
          <span className="ml-auto rounded-full bg-spot-blue/10 px-2 py-0.5 text-xs text-spot-navy font-medium">
            Phase 3
          </span>
        </div>
        <p className="text-sm text-gray-500">
          AI investigation is available in Phase 3. Spot's Granite model will analyze
          the evidence bundle above and produce a probable root cause, confidence score, and
          recommended accounting action for accountant review.
        </p>
      </div>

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

    </div>
  )
}
