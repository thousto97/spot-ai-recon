import { type ClassValue, clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatCurrency(value: string | number): string {
  const num = typeof value === 'string' ? parseFloat(value) : value
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
  }).format(num)
}

export function formatDate(dateStr: string | null | undefined): string {
  if (!dateStr) return '—'
  return new Date(dateStr + 'T00:00:00').toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

export function formatDateTime(dateStr: string | null | undefined): string {
  if (!dateStr) return '—'
  return new Date(dateStr).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export const SOURCE_LABELS: Record<string, string> = {
  GL: 'General Ledger',
  BANK: 'Bank Transactions',
  AP: 'AP / Payment Register',
  PROCESSOR: 'Processor Settlements',
}

export const EXCEPTION_LABELS: Record<string, string> = {
  PROCESSOR_FEE: 'Processor Fee',
  DUPLICATE: 'Duplicate',
  MISSING_GL: 'Missing GL',
  TIMING_DIFFERENCE: 'Timing Difference',
  AMBIGUOUS: 'Ambiguous',
  UNCLASSIFIED: 'Unclassified',
}

export const STATUS_LABELS: Record<string, string> = {
  NEW: 'New',
  INVESTIGATED: 'Investigated',
  READY_FOR_REVIEW: 'Ready for Review',
  REQUIRES_REVIEW: 'Requires Review',
  ESCALATED: 'Escalated',
  RESOLVED: 'Resolved',
}
