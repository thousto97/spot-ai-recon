import { CheckSquare } from 'lucide-react'

export function Resolutions() {
  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-spot-navy">Resolutions</h1>
        <p className="text-sm text-gray-500 mt-1">Approved accounting actions and export</p>
      </div>
      <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
        <CheckSquare className="mx-auto mb-3 text-spot-slate" size={32} />
        <p className="text-sm font-medium text-gray-600">Resolutions — Available in Phase 4</p>
        <p className="text-xs text-gray-400 mt-1">
          Approved journal entries and accounting actions will appear here, ready for export.
        </p>
      </div>
    </div>
  )
}
