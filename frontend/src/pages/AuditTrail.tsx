import { Clock } from 'lucide-react'

export function AuditTrail() {
  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-spot-navy">Audit Trail</h1>
        <p className="text-sm text-gray-500 mt-1">Append-only record of all Spot and human decisions</p>
      </div>
      <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
        <Clock className="mx-auto mb-3 text-spot-slate" size={32} />
        <p className="text-sm font-medium text-gray-600">Audit Trail — Available in Phase 4</p>
        <p className="text-xs text-gray-400 mt-1">
          Every AI investigation, human decision, modification, and approval will be recorded here.
        </p>
      </div>
    </div>
  )
}
