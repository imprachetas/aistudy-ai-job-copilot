import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { jobsApi, appApi } from '../lib/api'
import {
  Search, Filter, Play, RefreshCw, MapPin, DollarSign,
  ExternalLink, Zap, ChevronRight, CheckCircle, X, Star,
  Building2, Clock,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { formatDistanceToNow } from 'date-fns'

function ScoreBar({ score, label }: { score: number; label: string }) {
  const color = score >= 80 ? '#2dd4bf' : score >= 65 ? '#fbbf24' : '#94a3b8'
  return (
    <div className="space-y-1">
      <div className="flex justify-between">
        <span className="mono text-[10px] text-slate-500">{label}</span>
        <span className="mono text-[10px]" style={{ color }}>{Math.round(score)}</span>
      </div>
      <div className="h-1 bg-slate-800 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-1000"
          style={{ width: `${score}%`, background: color, boxShadow: `0 0 6px ${color}66` }}
        />
      </div>
    </div>
  )
}

function JobCard({ job, selected, onClick }: { job: any; selected: boolean; onClick: () => void }) {
  const score = Math.round(job.match_score ?? 0)
  const scoreColor = score >= 80 ? 'text-teal-400' : score >= 65 ? 'text-amber-400' : 'text-slate-400'
  const borderColor = score >= 80 ? 'border-teal-500/30' : score >= 65 ? 'border-amber-500/20' : 'border-slate-700'

  return (
    <div
      onClick={onClick}
      className={`p-4 rounded-xl border cursor-pointer transition-all duration-150 group
        ${selected
          ? 'bg-teal-500/8 border-teal-500/40 shadow-[0_0_20px_rgba(45,212,191,0.08)]'
          : `bg-slate-900 ${borderColor} hover:border-teal-500/20 hover:bg-slate-800/60`
        }`}
    >
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-slate-100 truncate">{job.title}</p>
          <div className="flex items-center gap-1.5 mt-0.5">
            <Building2 className="w-3 h-3 text-slate-500 flex-shrink-0" />
            <p className="text-xs text-slate-500 truncate">{job.company}</p>
          </div>
        </div>
        <div className="text-right flex-shrink-0">
          <p className={`mono text-lg font-semibold ${scoreColor}`}>{score}</p>
          <p className="mono text-[10px] text-slate-600">match</p>
        </div>
      </div>

      <div className="flex items-center gap-3 text-[11px] text-slate-500 mb-3">
        {job.location && (
          <span className="flex items-center gap-1">
            <MapPin className="w-3 h-3" />
            {job.is_remote ? 'Remote' : job.location}
          </span>
        )}
        {job.salary_min && (
          <span className="flex items-center gap-1">
            <DollarSign className="w-3 h-3" />
            {(job.salary_min / 100000).toFixed(0)}–{(job.salary_max / 100000).toFixed(0)} LPA
          </span>
        )}
        <span className="flex items-center gap-1 ml-auto">
          <Clock className="w-3 h-3" />
          {job.crawled_at ? formatDistanceToNow(new Date(job.crawled_at), { addSuffix: true }) : ''}
        </span>
      </div>

      <div className="flex flex-wrap gap-1">
        {(job.tech_stack ?? []).slice(0, 5).map((t: string) => (
          <span key={t} className="badge-slate text-[10px]">{t}</span>
        ))}
        {(job.tech_stack ?? []).length > 5 && (
          <span className="badge-slate text-[10px]">+{job.tech_stack.length - 5}</span>
        )}
      </div>

      <div className="flex items-center gap-2 mt-3">
        <span className={`badge text-[10px] ${
          job.source === 'linkedin' ? 'badge-violet'
          : job.source === 'naukri' ? 'badge-teal'
          : 'badge-slate'
        }`}>{job.source}</span>
        <ChevronRight className="w-3.5 h-3.5 text-slate-600 group-hover:text-teal-400 transition-colors ml-auto" />
      </div>
    </div>
  )
}

function JobDetail({ job, onApply }: { job: any; onApply: () => void }) {
  const score = Math.round(job.match_score ?? 0)
  const breakdown = job.breakdown ?? {}
  const dimensions = [
    { label: 'Skills match',    val: (breakdown.skills_score     ?? 0) * 100 },
    { label: 'Experience',      val: (breakdown.experience_score ?? 0) * 100 },
    { label: 'Domain',          val: (breakdown.domain_score     ?? 0) * 100 },
    { label: 'Seniority',       val: (breakdown.seniority_score  ?? 0) * 100 },
    { label: 'AI experience',   val: (breakdown.ai_exp_score     ?? 0) * 100 },
    { label: 'Salary fit',      val: (breakdown.salary_score     ?? 0) * 100 },
    { label: 'Location',        val: (breakdown.location_score   ?? 0) * 100 },
    { label: 'Architecture',    val: (breakdown.architecture_score ?? 0) * 100 },
  ]

  return (
    <div className="p-6 space-y-6 animate-slide-up">
      {/* Header */}
      <div>
        <div className="flex items-start gap-4 mb-4">
          <div className="flex-1">
            <h2 className="display text-xl text-slate-100">{job.title}</h2>
            <p className="text-sm text-slate-400 mt-1">{job.company}</p>
          </div>
          <div className="text-center">
            <div className={`mono text-4xl font-semibold ${
              score >= 80 ? 'text-teal-400' : score >= 65 ? 'text-amber-400' : 'text-slate-400'
            }`}>{score}</div>
            <p className="mono text-[10px] text-slate-500">match score</p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          {job.location && <span className="badge-slate"><MapPin className="w-3 h-3" />{job.is_remote ? 'Remote' : job.location}</span>}
          {job.salary_min && <span className="badge-emerald"><DollarSign className="w-3 h-3" />{(job.salary_min/100000).toFixed(0)}–{(job.salary_max/100000).toFixed(0)} LPA</span>}
          <span className={`badge-${job.source === 'linkedin' ? 'violet' : 'slate'}`}>{job.source}</span>
          {job.domain && <span className="badge-teal">{job.domain}</span>}
        </div>
      </div>

      {/* Why match */}
      {job.why_match && (
        <div className="p-4 rounded-lg bg-teal-500/8 border border-teal-500/20">
          <p className="mono text-[10px] text-teal-500 uppercase tracking-widest mb-2">Why this matches you</p>
          <p className="text-sm text-slate-300 leading-relaxed">{job.why_match}</p>
        </div>
      )}

      {/* Score breakdown */}
      <div>
        <p className="mono text-[10px] text-slate-500 uppercase tracking-widest mb-3">Score breakdown</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
          {dimensions.map(d => <ScoreBar key={d.label} score={d.val} label={d.label} />)}
        </div>
      </div>

      {/* Missing skills */}
      {(job.missing_skills ?? []).length > 0 && (
        <div>
          <p className="mono text-[10px] text-slate-500 uppercase tracking-widest mb-2">Missing skills</p>
          <div className="flex flex-wrap gap-2">
            {job.missing_skills.map((s: string) => (
              <span key={s} className="badge-rose"><X className="w-2.5 h-2.5" />{s}</span>
            ))}
          </div>
        </div>
      )}

      {/* Upskilling */}
      {(job.upskilling_suggestions ?? []).length > 0 && (
        <div>
          <p className="mono text-[10px] text-slate-500 uppercase tracking-widest mb-2">Upskilling suggestions</p>
          <div className="space-y-1.5">
            {job.upskilling_suggestions.map((s: string) => (
              <div key={s} className="flex items-center gap-2 text-xs text-slate-400">
                <Star className="w-3 h-3 text-amber-400 flex-shrink-0" />
                {s}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Tech stack */}
      {(job.tech_stack ?? []).length > 0 && (
        <div>
          <p className="mono text-[10px] text-slate-500 uppercase tracking-widest mb-2">Tech stack</p>
          <div className="flex flex-wrap gap-1.5">
            {job.tech_stack.map((t: string) => <span key={t} className="badge-teal">{t}</span>)}
          </div>
        </div>
      )}

      {/* JD summary */}
      {job.jd_summary && (
        <div>
          <p className="mono text-[10px] text-slate-500 uppercase tracking-widest mb-2">Role summary</p>
          <p className="text-sm text-slate-400 leading-relaxed">{job.jd_summary}</p>
        </div>
      )}

      {/* Actions */}
      <div className="flex gap-3 pt-2 border-t border-slate-800 sticky bottom-0 bg-slate-900 py-4">
        <button onClick={onApply} className="btn-primary flex-1 justify-center">
          <Zap className="w-4 h-4" /> Start application
        </button>
        {job.source_url && (
          <a href={job.source_url} target="_blank" rel="noopener noreferrer" className="btn-ghost">
            <ExternalLink className="w-4 h-4" />
          </a>
        )}
      </div>
    </div>
  )
}

export default function JobsPage() {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [minScore, setMinScore] = useState(0)
  const [remoteOnly, setRemoteOnly] = useState(false)
  const [showDiscoverForm, setShowDiscoverForm] = useState(false)
  const [currentPage, setCurrentPage] = useState(1)
  const [discoverKeywords, setDiscoverKeywords] = useState('Java, Spring Boot, Microservices')
  const [discoverLocation, setDiscoverLocation] = useState('Bangalore')
  const qc = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: ['jobs', 'list', minScore, remoteOnly, currentPage],
    queryFn:  () => jobsApi.list({
      page: currentPage, page_size: 20, min_score: minScore,
      ...(remoteOnly ? { is_remote: true } : {}),
    }).then(r => r.data),
  })

  const { data: selectedJob } = useQuery({
    queryKey: ['job', selectedId],
    queryFn:  () => jobsApi.get(selectedId!).then(r => r.data),
    enabled:  !!selectedId,
  })

  const discoverMut = useMutation({
    mutationFn: (payload: object) => jobsApi.discover(payload),
    onSuccess: () => {
      toast.success('Discovery started! Jobs will appear in ~30 seconds…')
      setShowDiscoverForm(false)
      // Poll for results every 5 seconds for 60 seconds
      let attempts = 0
      const poll = setInterval(() => {
        attempts++
        qc.invalidateQueries({ queryKey: ['jobs'] })
        if (attempts >= 12) {
          clearInterval(poll)
          toast.success('Discovery complete — check your job list!')
        }
      }, 5000)
    },
    onError: (e: any) => {
      const msg = e.response?.data?.detail ?? e.message ?? 'Discovery failed'
      toast.error(msg)
    },
  })

  const handleDiscover = () => {
    const keywords = discoverKeywords.split(',').map(k => k.trim()).filter(Boolean)
    discoverMut.mutate({
      keywords,
      location: discoverLocation.trim() || 'Bangalore',
      sources: ['linkedin', 'naukri', 'indeed', 'wellfound'],
      max_per_source: 20,
    })
  }

  const rankMut = useMutation({
    mutationFn: () => jobsApi.rank(),
    onSuccess:  () => { toast.success('Jobs re-ranked'); qc.invalidateQueries({ queryKey: ['jobs'] }) },
    onError:    () => toast.error('Ranking failed'),
  })

  const applyMut = useMutation({
    mutationFn: async (jobId: string) => {
      await appApi.customiseResume(jobId)
      await appApi.generateCoverLetter({ job_id: jobId })
      await appApi.draftEmail(jobId)
    },
    onSuccess: () => toast.success('Application drafted — check Pending Approvals'),
    onError:   () => toast.error('Application setup failed'),
  })

  const jobs = (data?.items ?? []).filter((j: any) =>
    !search || j.title.toLowerCase().includes(search.toLowerCase()) ||
    j.company.toLowerCase().includes(search.toLowerCase())
  )

  return (
    <div className="flex flex-col lg:flex-row h-full overflow-auto lg:overflow-hidden">
      {/* Left panel — list */}
      <div className="w-full lg:w-[380px] flex-shrink-0 lg:border-r border-slate-800 flex flex-col lg:h-screen">
        {/* Toolbar */}
        <div className="p-4 border-b border-slate-800 space-y-3">
          <div className="flex items-center justify-between">
            <h1 className="display text-lg text-slate-100">Job Discovery</h1>
            <div className="flex gap-1.5">
              <button onClick={() => rankMut.mutate()} disabled={rankMut.isPending} className="btn-ghost text-xs p-2">
                <RefreshCw className={`w-3.5 h-3.5 ${rankMut.isPending ? 'animate-spin' : ''}`} />
              </button>
              <button
                onClick={() => setShowDiscoverForm(v => !v)}
                disabled={discoverMut.isPending}
                className="btn-primary text-xs py-1.5 px-3"
              >
                <Play className="w-3 h-3" />
                {discoverMut.isPending ? 'Scanning…' : 'Discover'}
              </button>
            </div>
          </div>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500" />
            <input
              className="input pl-8 text-xs"
              placeholder="Search jobs, companies…"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 flex-1">
              <Filter className="w-3.5 h-3.5 text-slate-500 flex-shrink-0" />
              <span className="mono text-[10px] text-slate-500">Min score</span>
              <input
                type="range" min="0" max="90" step="5" value={minScore}
                onChange={e => setMinScore(Number(e.target.value))}
                className="flex-1 h-1 accent-teal-400"
              />
              <span className="mono text-[10px] text-teal-400 w-6">{minScore}</span>
            </div>
            <button
              onClick={() => setRemoteOnly(r => !r)}
              className={`badge text-[10px] cursor-pointer transition-colors ${remoteOnly ? 'badge-teal' : 'badge-slate'}`}
            >
              Remote
            </button>
          </div>
        </div>

        {/* Discover form */}
        {showDiscoverForm && (
          <div className="p-4 border-b border-slate-800 bg-slate-800/30 space-y-3">
            <p className="mono text-[10px] text-teal-400 uppercase tracking-widest">Configure discovery</p>
            <div>
              <p className="mono text-[10px] text-slate-500 mb-1">Keywords (comma separated)</p>
              <input
                className="input text-xs w-full"
                value={discoverKeywords}
                onChange={e => setDiscoverKeywords(e.target.value)}
                placeholder="Java, Spring Boot, Kafka, Docker"
              />
            </div>
            <div>
              <p className="mono text-[10px] text-slate-500 mb-1">Location</p>
              <input
                className="input text-xs w-full"
                value={discoverLocation}
                onChange={e => setDiscoverLocation(e.target.value)}
                placeholder="Bangalore, Hyderabad, Mumbai, Pune, Chennai, Delhi"
              />
            </div>
            <button
              onClick={handleDiscover}
              disabled={discoverMut.isPending}
              className="btn-primary text-xs w-full justify-center py-2"
            >
              <Play className="w-3 h-3" />
              {discoverMut.isPending ? 'Scanning all sources…' : 'Start Discovery'}
            </button>
          </div>
        )}

        {/* Count */}
        <div className="px-4 py-2 border-b border-slate-800/50">
          <p className="mono text-[10px] text-slate-600">{jobs.length} of {data?.total ?? 0} jobs · sorted by match score</p>
        </div>

        {/* List */}
        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {isLoading
            ? Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="card p-4 space-y-2">
                  <div className="skeleton h-4 w-3/4" />
                  <div className="skeleton h-3 w-1/2" />
                  <div className="skeleton h-3 w-full" />
                </div>
              ))
            : jobs.length === 0
              ? <div className="flex flex-col items-center justify-center py-16 gap-3">
                  <div className="p-3 rounded-full bg-slate-800">
                    <Search className="w-5 h-5 text-slate-600" />
                  </div>
                  <p className="text-xs text-slate-500 text-center">No jobs yet.<br />Click Discover to start.</p>
                  <button onClick={() => setShowDiscoverForm(true)} className="btn-primary text-xs">
                    <Play className="w-3 h-3" /> Discover jobs
                  </button>
                </div>
              : jobs.map((j: any) => (
                  <JobCard
                    key={j.id} job={j}
                    selected={j.id === selectedId}
                    onClick={() => setSelectedId(j.id)}
                  />
                ))
          }
        </div>

        {/* Pagination */}
        {(data?.total ?? 0) > 20 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-800 flex-shrink-0 bg-slate-900">
            <button
              onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
              disabled={currentPage === 1}
              className="btn-ghost text-xs py-1.5 px-3 disabled:opacity-30 disabled:cursor-not-allowed"
            >
              ← Prev
            </button>
            <div className="text-center">
              <p className="mono text-[10px] text-slate-400">
                Page {currentPage} of {Math.ceil((data?.total ?? 0) / 20)}
              </p>
              <p className="mono text-[10px] text-slate-600">
                {data?.total} total jobs
              </p>
            </div>
            <button
              onClick={() => setCurrentPage(p => p + 1)}
              disabled={currentPage >= Math.ceil((data?.total ?? 0) / 20)}
              className="btn-ghost text-xs py-1.5 px-3 disabled:opacity-30 disabled:cursor-not-allowed"
            >
              Next →
            </button>
          </div>
        )}
      </div>

      {/* Right panel — detail (desktop only) */}
      <div className="hidden lg:flex flex-1 overflow-y-auto">
        {selectedJob
          ? <JobDetail job={selectedJob} onApply={() => applyMut.mutate(selectedJob.id)} />
          : (
            <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
              <div className="relative">
                <div className="w-20 h-20 rounded-full border-2 border-slate-800 flex items-center justify-center">
                  <CheckCircle className="w-8 h-8 text-slate-700" />
                </div>
              </div>
              <div>
                <p className="text-slate-500 text-sm">Select a job to see details</p>
                <p className="mono text-[10px] text-slate-600 mt-1">Score breakdown · missing skills · apply</p>
              </div>
            </div>
          )
        }
      </div>

      {/* Mobile bottom sheet — shows job detail when a card is tapped */}
      {selectedJob && (
        <div
          className="lg:hidden fixed inset-0 z-50 flex flex-col justify-end"
          style={{ background: 'rgba(0,0,0,0.7)' }}
          onClick={() => setSelectedId(null)}
        >
          <div
            className="bg-slate-900 border-t border-slate-700 rounded-t-2xl max-h-[85vh] overflow-y-auto"
            onClick={e => e.stopPropagation()}
          >
            {/* Handle bar */}
            <div className="flex justify-center pt-3 pb-1">
              <div className="w-10 h-1 rounded-full bg-slate-600" />
            </div>
            {/* Close button */}
            <div className="flex items-center justify-between px-4 py-2 border-b border-slate-800">
              <p className="text-sm font-semibold text-slate-200 truncate flex-1 mr-4">
                {selectedJob.title}
              </p>
              <button
                onClick={() => setSelectedId(null)}
                className="btn-ghost text-xs py-1 px-2 flex-shrink-0"
              >
                Close
              </button>
            </div>
            <JobDetail job={selectedJob} onApply={() => { applyMut.mutate(selectedJob.id); setSelectedId(null) }} />
          </div>
        </div>
      )}
    </div>
  )
}