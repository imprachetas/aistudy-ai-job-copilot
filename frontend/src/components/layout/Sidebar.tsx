import { NavLink, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard, Briefcase, User, FileText,
  CheckCircle, BarChart3, MessageSquare, Zap,
  LogOut, ChevronLeft, Bot, Settings, DollarSign,
} from 'lucide-react'
import { useAuthStore } from '../../store'

const nav = [
  { to: '/',             icon: LayoutDashboard, label: 'Command Center'  },
  { to: '/jobs',         icon: Briefcase,       label: 'Job Discovery'   },
  { to: '/profile',      icon: User,            label: 'My Profile'      },
  { to: '/applications', icon: FileText,        label: 'Applications'    },
  { to: '/approvals',    icon: CheckCircle,     label: 'Pending Approval'},
  { to: '/tracker',      icon: BarChart3,       label: 'Tracker'         },
  { to: '/interview',    icon: MessageSquare,   label: 'Interview Prep'  },
  { to: '/salary',       icon: DollarSign,      label: 'Salary'          },
  { to: '/learning',     icon: Zap,             label: 'Learning'        },
  { to: '/settings',     icon: Settings,        label: 'Settings'        },
]

interface SidebarProps {
  collapsed: boolean
  onToggle: () => void
}

export function Sidebar({ collapsed, onToggle }: SidebarProps) {
  const { user, clearAuth } = useAuthStore()
  const navigate = useNavigate()

  return (
    <aside
      className={`flex flex-col h-screen border-r border-slate-800 transition-all duration-300 flex-shrink-0
        ${collapsed ? 'w-16' : 'w-64'}`}
      style={{ background: '#070f1e' }}
    >
      {/* Logo */}
      <div className={`flex items-center gap-3 px-4 py-4 border-b border-slate-800 ${collapsed ? 'justify-center' : ''}`}>
        <div className="relative flex-shrink-0">
          <div className="w-8 h-8 rounded-lg bg-teal-500/20 border border-teal-500/40 flex items-center justify-center">
            <Bot className="w-4 h-4 text-teal-400" />
          </div>
          <span className="absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full bg-teal-400 shadow-[0_0_6px_rgba(45,212,191,0.8)]">
            <span className="ping absolute inline-flex h-full w-full rounded-full bg-teal-400 opacity-75" />
          </span>
        </div>
        {!collapsed && (
          <div className="min-w-0">
            <p style={{ fontFamily: '"DM Serif Display",serif' }} className="text-sm font-semibold text-slate-100 leading-tight">Job Copilot</p>
            <p style={{ fontFamily: '"JetBrains Mono",monospace' }} className="text-[10px] text-teal-500 leading-tight">AI · Autonomous</p>
          </div>
        )}
      </div>

      {/* Nav links */}
      <nav className="flex-1 overflow-y-auto py-3 px-2 space-y-0.5">
        {nav.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to} to={to} end={to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-all duration-150 border
               ${isActive
                 ? 'text-teal-400 bg-teal-500/10 border-teal-500/20'
                 : 'text-slate-400 hover:text-teal-400 hover:bg-slate-800/60 border-transparent'
               }
               ${collapsed ? 'justify-center' : ''}`
            }
            title={collapsed ? label : undefined}
          >
            <Icon className="w-4 h-4 flex-shrink-0" />
            {!collapsed && <span className="font-medium truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      {/* User + collapse */}
      <div className="border-t border-slate-800 p-2 space-y-1">
        {!collapsed && user && (
          <div className="flex items-center gap-2 px-3 py-2">
            <div className="w-7 h-7 rounded-full bg-teal-500/20 border border-teal-500/30 flex items-center justify-center flex-shrink-0">
              <span style={{ fontFamily: '"JetBrains Mono",monospace' }} className="text-[10px] text-teal-400 font-semibold">
                {(user.full_name || user.email || 'U')[0].toUpperCase()}
              </span>
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-xs text-slate-300 truncate">{user.full_name ?? user.email}</p>
              <p style={{ fontFamily: '"JetBrains Mono",monospace' }} className="text-[10px] text-slate-500 truncate">{user.email}</p>
            </div>
          </div>
        )}
        <button
          onClick={() => { clearAuth(); navigate('/login') }}
          className={`flex items-center gap-3 w-full px-3 py-2 rounded-lg text-xs text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition-all ${collapsed ? 'justify-center' : ''}`}
          title="Logout"
        >
          <LogOut className="w-4 h-4 flex-shrink-0" />
          {!collapsed && 'Logout'}
        </button>
        {/* Collapse toggle — desktop only */}
        <button
          onClick={onToggle}
          className={`hidden lg:flex items-center gap-3 w-full px-3 py-2 rounded-lg text-xs text-slate-600 hover:text-slate-400 transition-all ${collapsed ? 'justify-center' : 'justify-end'}`}
        >
          <ChevronLeft className={`w-4 h-4 transition-transform duration-300 ${collapsed ? 'rotate-180' : ''}`} />
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </aside>
  )
}
