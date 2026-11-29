import { Settings as SettingsIcon } from 'lucide-react'

export function Settings() {
  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-spot-navy">Settings</h1>
        <p className="text-sm text-gray-500 mt-1">Accounting controls and reconciliation parameters</p>
      </div>

      {/* Preview of planned controls */}
      <div className="rounded-lg border border-gray-200 bg-white overflow-hidden mb-4">
        <div className="border-b border-gray-200 bg-gray-50 px-5 py-3">
          <h2 className="text-sm font-semibold text-gray-700">Reconciliation Tolerances</h2>
        </div>
        <div className="divide-y divide-gray-100">
          {[
            { label: 'Amount tolerance', value: '$0.01' },
            { label: 'Date tolerance (days)', value: '3 days' },
          ].map(({ label, value }) => (
            <div key={label} className="flex items-center justify-between px-5 py-3">
              <span className="text-sm text-gray-600">{label}</span>
              <span className="text-sm font-medium text-gray-400 italic">{value} (read-only — Phase 5)</span>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-lg border border-gray-200 bg-white overflow-hidden">
        <div className="border-b border-gray-200 bg-gray-50 px-5 py-3">
          <h2 className="text-sm font-semibold text-gray-700">Materiality Thresholds</h2>
        </div>
        <div className="divide-y divide-gray-100">
          {[
            { label: 'High materiality threshold', value: '$10,000.00' },
            { label: 'Medium materiality threshold', value: '$1,000.00' },
            { label: 'AI escalation confidence threshold', value: '50%' },
          ].map(({ label, value }) => (
            <div key={label} className="flex items-center justify-between px-5 py-3">
              <span className="text-sm text-gray-600">{label}</span>
              <span className="text-sm font-medium text-gray-400 italic">{value} (read-only — Phase 5)</span>
            </div>
          ))}
        </div>
      </div>

      <p className="mt-4 text-xs text-gray-400">
        Settings will become configurable in Phase 5. All controls operate on current hard-coded values from configuration.
      </p>
    </div>
  )
}
