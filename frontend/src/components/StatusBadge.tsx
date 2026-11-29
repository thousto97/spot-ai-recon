import { cn } from '@/lib/utils'
import type { ExceptionStatus } from '@/types/api'
import { STATUS_LABELS } from '@/lib/utils'

interface StatusBadgeProps {
  value: ExceptionStatus
  className?: string
}

const styles: Record<ExceptionStatus, string> = {
  NEW: 'bg-spot-blue/20 text-spot-navy border border-spot-blue/40',
  INVESTIGATED: 'bg-purple-100 text-purple-800 border border-purple-200',
  READY_FOR_REVIEW: 'bg-blue-100 text-blue-800 border border-blue-200',
  REQUIRES_REVIEW: 'bg-amber-100 text-amber-800 border border-amber-200',
  ESCALATED: 'bg-red-100 text-red-800 border border-red-200',
  RESOLVED: 'bg-green-100 text-green-700 border border-green-200',
}

export function StatusBadge({ value, className }: StatusBadgeProps) {
  return (
    <span className={cn('inline-flex items-center rounded px-2 py-0.5 text-xs font-medium', styles[value], className)}>
      {STATUS_LABELS[value] ?? value}
    </span>
  )
}
