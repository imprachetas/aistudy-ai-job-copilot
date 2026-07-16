import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { pipelineApi } from '../lib/api'
import { MessageSquare, ChevronDown, ChevronUp, DollarSign, Server, BookOpen, RefreshCw } from 'lucide-react'

function QuestionList({ questions, color = 'teal' }: { questions: string[]; color?: string }) {
  const [expanded, setExpanded] = useState(false)
  const shown = expanded ? questions : questions.slice(0, 5)
  const cls: Record<string, string> = {
    teal:   'border-l-teal-500/40',
    amber:  'border-l-amber-500/40',
    violet: 'border-l-violet-500/40',
  }
  return (
    <div className="space-y-2">
      {shown.map((q, i) => (
        <div key={i} className={`pl-3 border-l-2 ${cls[color]}`}>
          <p className="text-xs text-slate-300 leading-relaxed">{q}</p>
        </div>
      ))}
      {questions.length > 5 && (
        <button onClick={() => setExpanded(e => !e)} className="btn-ghost text-xs mt-2">
          {expanded
            ? <><ChevronUp   className="w-3.5 h-3.5" />Show less</>
            : <><ChevronDown className="w-3.5 h-3.5" />Show {questions.length - 5} more</>}
        </button>
      )}
    </div>
  )
}

export default function InterviewPage() {
  const [searchParams] = useSearchParams()
  const [selectedId, setSelectedId] = useState(searchParams.get('appId') ?? '')
  const [activeId,   setActiveId]   = useState(searchParams.get('appId') ?? '')

  // Update when URL param changes (e.g. navigating from Tracker)
  useEffect(() => {
    const id = searchParams.get('appId')
    if (id) { setSelectedId(id); setActiveId(id) }
  }, [searchParams])

  // Load list of submitted applications for the dropdown
  const { data: tracker } = useQuery({
    queryKey: ['tracker'],
    queryFn:  () => pipelineApi.tracker().then(r => r.data),
  })

  // Flatten all applications that have been submitted or further
  const submittedApps = Object.entries(tracker ?? {})
    .filter(([status]) => !['discovered', 'scored', 'draft_ready', 'pending_approval', 'approved', 'archived'].includes(status))
    .flatMap(([, apps]) => apps as any[])

  // Also include all apps so user can generate prep before interview is scheduled
  const allApps = Object.values(tracker ?? {}).flat() as any[]

  const { data, isLoading, refetch } = useQuery({
    queryKey: ['interview-prep', activeId],
    queryFn:  () => pipelineApi.interviewPrep(activeId).then(r => r.data),
    enabled:  !!activeId,
  })

  const handleGenerate = () => setActiveId(selectedId)

  return (
    <div className="p-6 space-y-6 max-w-3xl w-full">
      <div>
        <h1 className="display text-2xl text-slate-100">Interview Preparation</h1>
        <p className="mono text-xs text-slate-500 mt-1">Agent 13 · Company research · Questions · Salary benchmarks</p>
      </div>

      {/* Application selector */}
      <div className="card p-5 space-y-3">
        <p className="mono text-[10px] text-slate-500 uppercase tracking-widest">Select Application</p>

        {allApps.length > 0 ? (
          <div className="flex gap-2">
            <select
              className="input text-xs flex-1"
              value={selectedId}
              onChange={e => setSelectedId(e.target.value)}
            >
              <option value="">— Select an application —</option>
              {allApps.map((app: any) => (
                <option key={app.id} value={app.id}>
                  {app.job?.title ?? 'Unknown role'} @ {app.job?.company ?? '—'} [{(app.status ?? '').replace(/_/g,' ')}]
                </option>
              ))}
            </select>
            <button
              onClick={handleGenerate}
              disabled={!selectedId || isLoading}
              className="btn-primary text-xs px-4"
            >
              <BookOpen className="w-3.5 h-3.5" />
              {isLoading ? 'Generating…' : 'Generate'}
            </button>
          </div>
        ) : (
          <div className="p-4 rounded-lg bg-slate-800/40 border border-slate-700">
            <p className="text-xs text-slate-400">No applications found yet.</p>
            <p className="mono text-[10px] text-slate-600 mt-1">Start applying to jobs first — approved applications will appear here.</p>
          </div>
        )}
        <p className="mono text-[10px] text-slate-600">
          Tip: You can also click <strong>Prep</strong> on any card in the Tracker page to open this directly.
        </p>
      </div>

      {/* Loading */}
      {isLoading && (
        <div className="card p-10 flex flex-col items-center gap-4">
          <div className="w-8 h-8 border-2 border-teal-500 border-t-transparent rounded-full animate-spin" />
          <p className="mono text-xs text-teal-400">Agent 13 researching company and generating questions…</p>
        </div>
      )}

      {/* Results */}
      {data && !isLoading && (
        <div className="space-y-5">

          {/* Refresh button */}
          <div className="flex justify-end">
            <button onClick={() => refetch()} className="btn-ghost text-xs">
              <RefreshCw className="w-3.5 h-3.5" /> Regenerate
            </button>
          </div>

          {/* Company overview */}
          <div className="card p-5 space-y-3">
            <div className="flex items-center gap-2">
              <div className="w-1 h-4 rounded-full bg-teal-400" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Company overview</p>
            </div>
            <p className="text-sm text-slate-300 leading-relaxed">{data.company_summary}</p>
          </div>

          {/* Tech stack */}
          <div className="card p-5 space-y-3">
            <div className="flex items-center gap-2">
              <Server className="w-4 h-4 text-violet-400" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Tech stack analysis</p>
            </div>
            <p className="text-sm text-slate-300 leading-relaxed">{data.tech_stack_analysis}</p>
          </div>

          {/* Interview questions */}
          <div className="card p-5 space-y-4">
            <div className="flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-teal-400" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">
                Interview questions ({data.interview_questions?.length ?? 0})
              </p>
            </div>
            <QuestionList questions={data.interview_questions ?? []} color="teal" />
          </div>

          {/* System design */}
          {(data.system_design_questions?.length ?? 0) > 0 && (
            <div className="card p-5 space-y-4">
              <div className="flex items-center gap-2">
                <Server className="w-4 h-4 text-amber-400" />
                <p className="mono text-xs text-slate-400 uppercase tracking-widest">System design scenarios</p>
              </div>
              <QuestionList questions={data.system_design_questions} color="amber" />
            </div>
          )}

          {/* Salary benchmarks */}
          {data.salary_benchmarks && (
            <div className="card p-5 space-y-4">
              <div className="flex items-center gap-2">
                <DollarSign className="w-4 h-4 text-emerald-400" />
                <p className="mono text-xs text-slate-400 uppercase tracking-widest">Salary benchmarks</p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                {[
                  { label: 'Market min',    val: data.salary_benchmarks.min },
                  { label: 'Market median', val: data.salary_benchmarks.median },
                  { label: 'Market max',    val: data.salary_benchmarks.max },
                ].map(s => s.val ? (
                  <div key={s.label} className="bg-slate-800 rounded-lg p-3 text-center">
                    <p className="mono text-[10px] text-slate-500 mb-1">{s.label}</p>
                    <p className="stat-number text-emerald-400 text-xl">₹{(s.val / 100000).toFixed(0)}L</p>
                  </div>
                ) : null)}
              </div>
            </div>
          )}

          {/* Mock plan */}
          {data.mock_interview_plan && (
            <div className="card p-5 space-y-3">
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Mock interview plan</p>
              <p className="text-sm text-slate-300 leading-relaxed whitespace-pre-wrap">{data.mock_interview_plan}</p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
