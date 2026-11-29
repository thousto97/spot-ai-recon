import { cn } from '@/lib/utils'
import type { Materiality } from '@/types/api'

interface MaterialityBadgeProps {
  value: Materiality
  className?: string
}

const styles: Record<Materiality, string> = {
  HIGH: 'bg-red-100 text-red-800 border border-red-200',
  MEDIUM: 'bg-amber-100 text-amber-800 border border-amber-200',
  LOW: 'bg-green-100 text-green-700 border border-green-200',
}

export function MaterialityBadge({ value, className }: MaterialityBadgeProps) {
  return (
    <span className={cn('inline-flex items-center rounded px-2 py-0.5 text-xs font-medium', styles[value], className)}>
      {value}
    </span>
  )
}
