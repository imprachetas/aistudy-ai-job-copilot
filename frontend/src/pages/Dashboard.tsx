import { useQuery } from '@tanstack/react-query'
import { pipelineApi, jobsApi, appApi } from '../lib/api'
import {
  Zap, TrendingUp, Clock, CheckCircle2, AlertCircle,
  ChevronRight, RefreshCw, Target,
} from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'

function ScoreRing({ score }: { score: number }) {
  const color = score >= 80 ? '#2dd4bf' : score >= 65 ? '#fbbf24' : '#94a3b8'
  const r = 28; const circ = 2 * Math.PI * r
  const dash = (score / 100) * circ
  return (
    <div className="relative w-16 h-16 flex-shrink-0">
      <svg width="64" height="64" className="-rotate-90">
        <circle cx="32" cy="32" r={r} fill="none" stroke="#1e293b" strokeWidth="4" />
        <circle
          cx="32" cy="32" r={r} fill="none"
          stroke={color} strokeWidth="4"
          strokeDasharray={`${dash} ${circ}`}
          strokeLinecap="round"
          style={{ filter: `drop-shadow(0 0 6px ${color}88)`, transition: 'stroke-dasharray 1s ease' }}
        />
      </svg>
      <span className="mono absolute inset-0 flex items-center justify-center text-xs font-semibold"
        style={{ color }}>{score}</span>
    </div>
  )
}

function RadarWidget({ jobCount }: { jobCount: number }) {
  return (
    <div className="relative w-40 h-40 flex-shrink-0">
      {/* Grid circles */}
      {[1,2,3,4].map(i => (
        <div key={i} className="absolute inset-0 flex items-center justify-center">
          <div
            className="rounded-full border border-teal-500/10"
            style={{ width: `${i * 25}%`, height: `${i * 25}%` }}
          />
        </div>
      ))}
      {/* Cross hairs */}
      <div className="absolute inset-0 flex items-center justify-center">
        <div className="w-full h-px bg-teal-500/10" />
      </div>
      <div className="absolute inset-0 flex items-center justify-center">
        <div className="h-full w-px bg-teal-500/10" />
      </div>
      {/* Sweep arm - rotates via CSS animation */}
      <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
        <div className="radar-sweep w-full h-full relative flex items-center justify-center">
          <div
            className="absolute left-1/2 top-1/2 w-1/2 h-0.5 origin-left -translate-y-1/2"
            style={{
              background: 'linear-gradient(90deg, rgba(45,212,191,0.9) 0%, rgba(45,212,191,0.3) 60%, transparent 100%)',
              boxShadow: '0 0 6px rgba(45,212,191,0.5)',
              borderRadius: '0 2px 2px 0',
            }}
          />
        </div>
      </div>
      {/* Center dot */}
      <div className="absolute inset-0 flex items-center justify-center">
        <div className="w-2 h-2 rounded-full bg-teal-400 shadow-[0_0_8px_rgba(45,212,191,0.9)]" />
      </div>
      {/* Blips */}
      {[
        { x: 55, y: 35, delay: '0s' },
        { x: 30, y: 65, delay: '1.2s' },
        { x: 72, y: 60, delay: '2.4s' },
        { x: 45, y: 20, delay: '3.0s' },
      ].map((b, i) => (
        <div
          key={i}
          className="absolute w-1.5 h-1.5 rounded-full bg-teal-400 radar-blip"
          style={{
            left: `${b.x}%`, top: `${b.y}%`,
            boxShadow: '0 0 6px rgba(45,212,191,0.9)',
            animationDelay: b.delay,
            animation: `pingRing 2s ${b.delay} cubic-bezier(0,0,0.2,1) infinite`,
          }}
        />
      ))}
      {/* Label */}
      <div className="absolute -bottom-6 left-0 right-0 text-center">
        <span className="mono text-[10px] text-teal-500">{jobCount} jobs live</span>
      </div>
    </div>
  )
}

function StatCard({ label, value, icon: Icon, color = 'teal', sub }: {
  label: string; value: string | number; icon: any; color?: string; sub?: string
}) {
  const colors: Record<string, string> = {
    teal:    'text-teal-400',
    amber:   'text-amber-400',
    emerald: 'text-emerald-400',
    rose:    'text-rose-400',
    violet:  'text-violet-400',
  }
  return (
    <div className="card p-5 flex items-start gap-4">
      <div className={`p-2.5 rounded-lg bg-slate-800 ${colors[color]}`}>
        <Icon className="w-4 h-4" />
      </div>
      <div>
        <p className="stat-label mb-1">{label}</p>
        <p className={`stat-number ${colors[color]}`}>{value}</p>
        {sub && <p className="mono text-[10px] text-slate-600 mt-1">{sub}</p>}
      </div>
    </div>
  )
}

function JobRow({ job }: { job: any }) {
  const navigate = useNavigate()
  const score = job.match_score ?? 0
  const scoreColor = score >= 80 ? 'badge-teal' : score >= 65 ? 'badge-amber' : 'badge-slate'
  return (
    <div
      className="flex items-center gap-3 p-3 rounded-lg hover:bg-slate-800/50 cursor-pointer transition-all group"
      onClick={() => navigate(`/jobs?id=${job.id}`)}
    >
      {/* Score — simple badge on mobile, ring on desktop */}
      <div className="hidden sm:block flex-shrink-0">
        <ScoreRing score={Math.round(score)} />
      </div>
      <div className="sm:hidden flex-shrink-0 w-10 h-10 rounded-full flex items-center justify-center"
           style={{background: score >= 80 ? 'rgba(45,212,191,0.15)' : score >= 65 ? 'rgba(251,191,36,0.15)' : 'rgba(148,163,184,0.1)',
                   border: `1px solid ${score >= 80 ? 'rgba(45,212,191,0.3)' : score >= 65 ? 'rgba(251,191,36,0.3)' : 'rgba(148,163,184,0.2)'}`}}>
        <span className="text-xs font-semibold"
              style={{color: score >= 80 ? '#2dd4bf' : score >= 65 ? '#fbbf24' : '#94a3b8'}}>
          {Math.round(score)}
        </span>
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm text-slate-200 font-medium leading-snug"
           style={{overflow:'hidden', display:'-webkit-box', WebkitLineClamp:2, WebkitBoxOrient:'vertical'}}>
          {job.title}
        </p>
        <p className="text-xs text-slate-500 mt-0.5 truncate">{job.company}</p>
        <p className="mono text-[10px] text-slate-600 mt-0.5">
          {job.crawled_at ? formatDistanceToNow(new Date(job.crawled_at), { addSuffix: true }) : ''}
        </p>
      </div>
      <div className="flex flex-col items-end gap-1 flex-shrink-0">
        <span className={scoreColor}>{Math.round(score)}%</span>
        <ChevronRight className="w-4 h-4 text-slate-600 group-hover:text-teal-400 transition-colors" />
      </div>
    </div>
  )
}

function ApprovalRow({ app }: { app: any }) {
  const navigate = useNavigate()
  return (
    <div
      className="flex items-center gap-3 p-3 rounded-lg hover:bg-slate-800/50 cursor-pointer transition-all group border border-amber-500/10 hover:border-amber-500/30"
      onClick={() => navigate(`/approvals?id=${app.id}`)}
    >
      <div className="p-2 rounded-lg bg-amber-500/10">
        <AlertCircle className="w-4 h-4 text-amber-400" />
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm text-slate-200 font-medium truncate">{app.job?.title ?? 'Job application'}</p>
        <p className="text-xs text-slate-500">{app.job?.company ?? ''} · Awaiting your review</p>
      </div>
      <span className="badge-amber flex-shrink-0">Approve</span>
      <ChevronRight className="w-4 h-4 text-slate-600 group-hover:text-amber-400 transition-colors" />
    </div>
  )
}

export default function Dashboard() {
  const navigate = useNavigate()

  const { data: analytics } = useQuery({
    queryKey: ['analytics'],
    queryFn:  () => pipelineApi.analytics(30).then(r => r.data),
  })

  const { data: jobsData } = useQuery({
    queryKey: ['jobs', 'top'],
    queryFn:  () => jobsApi.list({ page: 1, page_size: 6, min_score: 0 }).then(r => r.data),
  })

  const { data: pendingData } = useQuery({
    queryKey: ['approvals'],
    queryFn:  () => appApi.pendingApprovals().then(r => r.data),
  })

  const handleDiscover = async () => {
    try {
      await jobsApi.discover({
        keywords: ['Java', 'Spring Boot', 'Microservices', 'Agentic AI'],
        location: 'Bangalore',
        sources: ['linkedin', 'naukri', 'indeed', 'wellfound'],
        max_per_source: 20,
      })
      toast.success('Discovery started! Jobs will appear in ~30 seconds…')
      // Refresh after 10s
      setTimeout(() => {
        window.location.reload()
      }, 15000)
    } catch {
      toast.error('Discovery failed — check backend connection')
    }
  }

  const jobs = jobsData?.items ?? []
  const approvals = Array.isArray(pendingData) ? pendingData : []
  const totalJobs = jobsData?.total ?? 0

  return (
    <div className="p-6 space-y-6 stagger">

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div>
          <h1 className="display text-2xl text-slate-100">Command Center</h1>
          <p className="mono text-xs text-slate-500 mt-1">AI Job Copilot · Autonomous mode</p>
        </div>
        <div className="flex gap-2">
          <button onClick={handleDiscover} className="btn-ghost text-xs">
            <RefreshCw className="w-3.5 h-3.5" /> Run discovery
          </button>
          <button onClick={() => navigate('/jobs')} className="btn-primary text-xs">
            <Target className="w-3.5 h-3.5" /> View all jobs
          </button>
        </div>
      </div>

      {/* Top row — radar + stats */}
      <div className="grid grid-cols-1 md:grid-cols-5 gap-4 sm:gap-5">
        {/* Radar */}
        <div className="card p-4 sm:p-6 flex flex-col items-center justify-center gap-3 sm:gap-4 md:col-span-1">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-widest">Live Radar</p>
          <RadarWidget jobCount={totalJobs} />
          <div className="mt-6 text-center space-y-1">
            <p className="mono text-[10px] text-slate-600">Scanning 8 sources</p>
            <p className="mono text-[10px] text-teal-500">● Active</p>
          </div>
        </div>

        {/* Stats */}
        <div className="md:col-span-4 grid grid-cols-2 gap-3 sm:gap-4">
          <StatCard
            label="Jobs discovered"
            value={analytics?.total_jobs_discovered ?? totalJobs}
            icon={Briefcase}
            color="teal"
            sub="Last 30 days"
          />
          <StatCard
            label="Applications"
            value={analytics?.total_applications ?? 0}
            icon={FileText}
            color="violet"
            sub="All time"
          />
          <StatCard
            label="Response rate"
            value={`${Math.round((analytics?.response_rate ?? 0) * 100)}%`}
            icon={TrendingUp}
            color="emerald"
            sub="Industry avg: 8%"
          />
          <StatCard
            label="Pending approval"
            value={approvals.length}
            icon={Clock}
            color="amber"
            sub="Awaiting your review"
          />
        </div>
      </div>

      {/* Bottom row — jobs + approvals */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">

        {/* Top matched jobs */}
        <div className="card p-5 xl:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <div className="w-1.5 h-4 rounded-full bg-teal-400 shadow-[0_0_8px_rgba(45,212,191,0.6)]" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Top Matched Jobs</p>
            </div>
            <button onClick={() => navigate('/jobs')} className="mono text-[10px] text-teal-500 hover:text-teal-300 transition-colors">
              View all →
            </button>
          </div>
          <div className="space-y-1">
            {jobs.length === 0
              ? <EmptyState icon={Target} message="No jobs yet — run discovery to start" action={handleDiscover} actionLabel="Run discovery" />
              : jobs.map((j: any) => <JobRow key={j.id} job={j} />)
            }
          </div>
        </div>

        {/* Pending approvals */}
        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <div className="w-1.5 h-4 rounded-full bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.6)]" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Pending Approval</p>
              {approvals.length > 0 && (
                <span className="badge-amber text-[10px]">{approvals.length}</span>
              )}
            </div>
            <button onClick={() => navigate('/approvals')} className="mono text-[10px] text-amber-500 hover:text-amber-300 transition-colors">
              View all →
            </button>
          </div>
          <div className="space-y-2">
            {approvals.length === 0
              ? <EmptyState icon={CheckCircle2} message="All clear — no pending approvals" />
              : approvals.slice(0, 5).map((a: any) => <ApprovalRow key={a.id} app={a} />)
            }
          </div>
        </div>
      </div>

      {/* Status breakdown */}
      {analytics?.status_breakdown && (
        <div className="card p-5">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-widest mb-4">Pipeline Overview</p>
          <div className="flex flex-wrap gap-3">
            {Object.entries(analytics.status_breakdown).map(([status, count]: any) => (
              <div key={status} className="flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-800 border border-slate-700">
                <span className="mono text-[10px] text-slate-500 uppercase">{status.replace(/_/g, ' ')}</span>
                <span className="mono text-xs text-teal-400 font-semibold">{count}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function EmptyState({ icon: Icon, message, action, actionLabel }: {
  icon: any; message: string; action?: () => void; actionLabel?: string
}) {
  return (
    <div className="flex flex-col items-center justify-center py-10 gap-3 text-center">
      <div className="p-3 rounded-full bg-slate-800">
        <Icon className="w-5 h-5 text-slate-600" />
      </div>
      <p className="text-xs text-slate-500">{message}</p>
      {action && actionLabel && (
        <button onClick={action} className="btn-ghost text-xs">{actionLabel}</button>
      )}
    </div>
  )
}

// Fix missing import
import { Briefcase, FileText } from 'lucide-react'