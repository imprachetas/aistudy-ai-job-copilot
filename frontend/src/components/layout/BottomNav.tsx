/**
 * Mobile bottom navigation bar — appears only on small screens (< lg).
 * Shows 5 most important destinations. Replaces the need to open the sidebar drawer.
 */
import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, Briefcase, CheckCircle, FileText, User,
} from 'lucide-react'

const TABS = [
  { to: '/',             icon: LayoutDashboard, label: 'Home'      },
  { to: '/jobs',         icon: Briefcase,       label: 'Jobs'       },
  { to: '/approvals',    icon: CheckCircle,     label: 'Approvals'  },
  { to: '/applications', icon: FileText,        label: 'Applied'    },
  { to: '/profile',      icon: User,            label: 'Profile'    },
]

export function BottomNav() {
  return (
    <nav
      className="lg:hidden fixed bottom-0 left-0 right-0 z-30 border-t border-slate-800 flex items-center safe-area-pb"
      style={{ background: '#070f1e' }}
    >
      {TABS.map(({ to, icon: Icon, label }) => (
        <NavLink
          key={to} to={to} end={to === '/'}
          className={({ isActive }) =>
            `flex-1 flex flex-col items-center justify-center py-2 gap-0.5 transition-colors
             ${isActive ? 'text-teal-400' : 'text-slate-500'}`
          }
        >
          <Icon className="w-5 h-5" />
          <span className="text-[10px] font-medium">{label}</span>
        </NavLink>
      ))}
    </nav>
  )
}
