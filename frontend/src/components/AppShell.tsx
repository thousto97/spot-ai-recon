import { NavLink, Outlet } from 'react-router-dom'
import { SpotLogo } from '@/components/SpotLogo'
import { cn } from '@/lib/utils'
import {
  LayoutDashboard,
  Search,
  CheckSquare,
  Clock,
  Database,
  Settings,
} from 'lucide-react'

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', Icon: LayoutDashboard, end: true },
  { to: '/spotlight', label: 'Spotlight', Icon: Search },
  { to: '/resolutions', label: 'Resolutions', Icon: CheckSquare },
  { to: '/audit', label: 'Audit Trail', Icon: Clock },
  { to: '/data', label: 'Data', Icon: Database },
  { to: '/settings', label: 'Settings', Icon: Settings },
]

export function AppShell() {
  return (
    <div className="flex h-screen overflow-hidden bg-spot-cream">
      {/* Sidebar */}
      <aside className="flex w-56 flex-col bg-spot-navy text-white shadow-lg">
        {/* Brand */}
        <div className="flex items-center gap-3 px-5 py-5 border-b border-white/10">
          <SpotLogo size={32} fill="white" />
          <div>
            <div className="text-base font-semibold tracking-tight">Spot</div>
            <div className="text-[10px] text-white/60 leading-tight">AI accounting companion</div>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto py-4 px-2">
          <ul className="space-y-0.5">
            {NAV_ITEMS.map(({ to, label, Icon, end }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  end={end}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors',
                      isActive
                        ? 'bg-spot-blue/30 text-white font-medium'
                        : 'text-white/70 hover:bg-white/10 hover:text-white'
                    )
                  }
                >
                  <Icon size={16} />
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        {/* Footer */}
        <div className="border-t border-white/10 px-5 py-3">
          <p className="text-[10px] text-white/40">Spot does the searching.</p>
          <p className="text-[10px] text-white/40">You make the call.</p>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
