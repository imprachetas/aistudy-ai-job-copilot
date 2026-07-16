import { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { pipelineApi } from '../lib/api'
import api from '../lib/api'
import {
  Zap, RotateCcw, TrendingUp, TrendingDown, Minus,
  Save, Info, Plus, X,
} from 'lucide-react'
import toast from 'react-hot-toast'

const BASE_WEIGHTS: Array<{ key: string; label: string; base: number; desc: string }> = [
  { key: 'skills',       label: 'Skills match',      base: 30, desc: 'How well your skills match the JD requirements' },
  { key: 'experience',   label: 'Experience years',  base: 20, desc: 'Years of relevant experience vs. required' },
  { key: 'domain',       label: 'Domain expertise',  base: 15, desc: 'BFSI, Fintech, AI etc. domain alignment' },
  { key: 'seniority',    label: 'Seniority level',   base: 10, desc: 'Senior/Lead/Principal match' },
  { key: 'ai_exp',       label: 'AI experience',     base: 10, desc: 'LangGraph, RAG, LLM, Agentic AI etc.' },
  { key: 'salary',       label: 'Salary fit',        base:  8, desc: 'Posted range vs. your expectations' },
  { key: 'location',     label: 'Location / remote', base:  5, desc: 'City match or remote preference' },
  { key: 'architecture', label: 'Architecture',      base:  2, desc: 'Microservices, K8s, distributed systems' },
]

const TONES = ['formal', 'professional', 'casual', 'energetic', 'concise']

const QUICK_FEEDBACK = [
  { label: 'More AI roles',       action: 'prefer_ai_roles' },
  { label: 'More remote jobs',    action: 'prefer_remote' },
  { label: 'Higher salary only',  action: 'prefer_higher_salary' },
  { label: 'More senior roles',   action: 'prefer_senior' },
  { label: 'BFSI domain only',    action: 'prefer_bfsi' },
  { label: 'Fintech startups',    action: 'prefer_fintech' },
  { label: 'Product companies',   action: 'prefer_product' },
  { label: 'No service companies',action: 'reject_service' },
]

export default function LearningPage() {
  const qc = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: ['learning-summary'],
    queryFn:  () => pipelineApi.learningSummary().then(r => r.data),
  })

  // Editable weight overrides — user can manually set weights
  const [weightOverrides, setWeightOverrides] = useState<Record<string, number>>({})
  const [totalWeight, setTotalWeight]         = useState(100)
  const [tonePref, setTonePref]               = useState('professional')
  const [minSalary, setMinSalary]             = useState('')
  const [maxAge, setMaxAge]                   = useState('')   // max job age in days
  const [excludeKeywords, setExcludeKeywords] = useState<string[]>([])
  const [newExclude, setNewExclude]           = useState('')
  const [preferKeywords, setPreferKeywords]   = useState<string[]>([])
  const [newPrefer, setNewPrefer]             = useState('')

  const adjustments: Record<string, number> = data?.weight_adjustments ?? {}
  const suppressedSources: string[]         = data?.suppressed_sources  ?? []
  const approvedPatterns: string[]          = data?.top_approved_patterns ?? []

  useEffect(() => {
    if (!data) return
    setTonePref(data.tone_preference || 'professional')
    setMinSalary(String(data.min_salary_lpa || ''))
    setMaxAge(String(data.max_job_age_days || ''))
    setExcludeKeywords(data.exclude_keywords || [])
    setPreferKeywords(data.prefer_keywords || [])
    if (data.weight_overrides) setWeightOverrides(data.weight_overrides)
  }, [data])

  // Recalculate total whenever overrides change
  useEffect(() => {
    const vals = BASE_WEIGHTS.map(w => weightOverrides[w.key] ?? w.base)
    setTotalWeight(vals.reduce((a, b) => a + b, 0))
  }, [weightOverrides])

  const setWeight = (key: string, val: number) => {
    setWeightOverrides(prev => ({ ...prev, [key]: val }))
  }

  const resetMut = useMutation({
    mutationFn: () => pipelineApi.submitFeedback({ action: 'reset' }),
    onSuccess:  () => {
      setWeightOverrides({})
      toast.success('Learning model reset to defaults')
      qc.invalidateQueries({ queryKey: ['learning-summary'] })
    },
    onError: () => toast.error('Reset failed'),
  })

  const saveMut = useMutation({
    mutationFn: () => api.patch('/api/v1/pipeline/learning-config', {
      weight_overrides:  weightOverrides,
      tone_preference:   tonePref,
      min_salary_lpa:    minSalary ? parseFloat(minSalary) : null,
      max_job_age_days:  maxAge    ? parseInt(maxAge, 10)  : null,
      exclude_keywords:  excludeKeywords,
      prefer_keywords:   preferKeywords,
    }),
    onSuccess: () => {
      toast.success('Learning preferences saved')
      qc.invalidateQueries({ queryKey: ['learning-summary'] })
    },
    onError: () => toast.error('Failed to save — using local state'),
  })

  const feedbackMut = useMutation({
    mutationFn: (action: string) => pipelineApi.submitFeedback({ action, learn: true }),
    onSuccess: () => {
      toast.success('Feedback captured — scoring will adjust')
      qc.invalidateQueries({ queryKey: ['learning-summary'] })
    },
    onError: () => toast.error('Failed'),
  })

  const totalOk = Math.abs(totalWeight - 100) < 1

  return (
    <div className="p-3 sm:p-6 space-y-5 max-w-3xl">
      {/* Header */}
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="display text-xl sm:text-2xl text-slate-100">Learning & Feedback</h1>
          <p className="mono text-xs text-slate-500 mt-1">Agent 16 · Adaptive scoring model</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => resetMut.mutate()} disabled={resetMut.isPending} className="btn-ghost text-xs">
            <RotateCcw className={`w-3.5 h-3.5 ${resetMut.isPending ? 'animate-spin' : ''}`} />
            Reset
          </button>
          <button onClick={() => saveMut.mutate()} disabled={saveMut.isPending} className="btn-primary text-xs">
            <Save className="w-3.5 h-3.5" />
            {saveMut.isPending ? 'Saving...' : 'Save'}
          </button>
        </div>
      </div>

      {/* Scoring weights — editable sliders */}
      <div className="card p-4 sm:p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-1 h-4 rounded-full bg-teal-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Scoring weights</p>
          </div>
          <div className="flex items-center gap-2">
            <span className={`mono text-xs font-medium ${totalOk ? 'text-teal-400' : 'text-rose-400'}`}>
              Total: {totalWeight}%
            </span>
            {!totalOk && <span className="mono text-[10px] text-rose-400">must sum to 100</span>}
          </div>
        </div>

        <div className="space-y-4">
          {BASE_WEIGHTS.map(w => {
            const adj       = adjustments[w.key] ?? 0
            const override  = weightOverrides[w.key]
            const effective = override !== undefined ? override : Math.max(0, w.base + adj)
            const isCustom  = override !== undefined

            return (
              <div key={w.key} className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className="text-xs text-slate-300 font-medium">{w.label}</span>
                    {adj > 0 && !isCustom && <TrendingUp  className="w-3 h-3 text-emerald-400 flex-shrink-0" />}
                    {adj < 0 && !isCustom && <TrendingDown className="w-3 h-3 text-rose-400 flex-shrink-0" />}
                    {isCustom            && <span className="badge-amber text-[9px]">custom</span>}
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <input
                      type="number"
                      min={0} max={60}
                      value={effective}
                      onChange={e => setWeight(w.key, parseInt(e.target.value, 10) || 0)}
                      className="w-12 bg-slate-800 border border-slate-700 rounded px-1.5 py-0.5 text-xs mono text-teal-400 text-right"
                    />
                    <span className="mono text-xs text-slate-500">%</span>
                    {isCustom && (
                      <button
                        onClick={() => setWeightOverrides(prev => {
                          const n = { ...prev }; delete n[w.key]; return n
                        })}
                        className="text-slate-600 hover:text-rose-400"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                </div>
                <input
                  type="range"
                  min={0} max={60} step={1}
                  value={effective}
                  onChange={e => setWeight(w.key, parseInt(e.target.value, 10))}
                  className="w-full h-1.5 rounded-full appearance-none cursor-pointer"
                  style={{
                    background: `linear-gradient(to right, ${isCustom ? '#f59e0b' : '#2dd4bf'} ${(effective / 60) * 100}%, #1e293b ${(effective / 60) * 100}%)`,
                  }}
                />
                <p className="mono text-[10px] text-slate-600">{w.desc}  · base: {w.base}%</p>
              </div>
            )
          })}
        </div>
        <p className="mono text-[10px] text-slate-600">
          Amber = manually overridden · teal = auto-learned · adjust sliders or type values directly
        </p>
      </div>

      {/* Preferences */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {/* Cover letter tone */}
        <div className="card p-4 space-y-3">
          <div className="flex items-center gap-2">
            <Zap className="w-4 h-4 text-violet-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Cover letter tone</p>
          </div>
          <div className="flex gap-2 flex-wrap">
            {TONES.map(t => (
              <button
                key={t}
                onClick={() => setTonePref(t)}
                className={t === tonePref ? 'badge-violet cursor-pointer' : 'badge-slate cursor-pointer hover:border-violet-500/40'}
              >
                {t}
              </button>
            ))}
          </div>
          <p className="mono text-[10px] text-slate-600">Applied to all generated cover letters</p>
        </div>

        {/* Salary & freshness filters */}
        <div className="card p-4 space-y-3">
          <div className="flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-emerald-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Job filters</p>
          </div>
          <div className="space-y-2">
            <div className="space-y-1">
              <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Min salary (LPA)</p>
              <input
                type="number"
                className="input text-xs"
                value={minSalary}
                onChange={e => setMinSalary(e.target.value)}
                placeholder="e.g. 20 — skip jobs below 20 LPA"
              />
            </div>
            <div className="space-y-1">
              <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Max job age (days)</p>
              <input
                type="number"
                className="input text-xs"
                value={maxAge}
                onChange={e => setMaxAge(e.target.value)}
                placeholder="e.g. 7 — only jobs posted within 7 days"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Keyword preferences */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {/* Prefer keywords */}
        <div className="card p-4 space-y-3">
          <div className="flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-teal-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Prefer (boost score)</p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {preferKeywords.map((kw: string) => (
              <span key={kw} className="badge-teal flex items-center gap-1">
                {kw}
                <button onClick={() => setPreferKeywords(prev => prev.filter(k => k !== kw))}>
                  <X className="w-2.5 h-2.5" />
                </button>
              </span>
            ))}
          </div>
          <div className="flex gap-2">
            <input
              className="input text-xs flex-1"
              value={newPrefer}
              onChange={e => setNewPrefer(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && newPrefer.trim()) {
                  setPreferKeywords(prev => [...prev, newPrefer.trim()])
                  setNewPrefer('')
                }
              }}
              placeholder="e.g. Agentic AI, BFSI"
            />
            <button
              onClick={() => { if (newPrefer.trim()) { setPreferKeywords(prev => [...prev, newPrefer.trim()]); setNewPrefer('') } }}
              className="btn-ghost text-xs px-2"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
          </div>
          <p className="mono text-[10px] text-slate-600">Jobs matching these get +5% score bonus</p>
        </div>

        {/* Exclude keywords */}
        <div className="card p-4 space-y-3">
          <div className="flex items-center gap-2">
            <TrendingDown className="w-4 h-4 text-rose-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Exclude (hide from results)</p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {excludeKeywords.map((kw: string) => (
              <span key={kw} className="badge-rose flex items-center gap-1">
                {kw}
                <button onClick={() => setExcludeKeywords(prev => prev.filter(k => k !== kw))}>
                  <X className="w-2.5 h-2.5" />
                </button>
              </span>
            ))}
          </div>
          <div className="flex gap-2">
            <input
              className="input text-xs flex-1"
              value={newExclude}
              onChange={e => setNewExclude(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && newExclude.trim()) {
                  setExcludeKeywords(prev => [...prev, newExclude.trim()])
                  setNewExclude('')
                }
              }}
              placeholder="e.g. .NET, PHP, service company"
            />
            <button
              onClick={() => { if (newExclude.trim()) { setExcludeKeywords(prev => [...prev, newExclude.trim()]); setNewExclude('') } }}
              className="btn-ghost text-xs px-2"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
          </div>
          <p className="mono text-[10px] text-slate-600">Jobs matching these are filtered out entirely</p>
        </div>
      </div>

      {/* Auto-learned patterns */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {approvedPatterns.length > 0 && (
          <div className="card p-4 space-y-3">
            <div className="flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-emerald-400" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Patterns from approvals</p>
            </div>
            <div className="flex gap-2 flex-wrap">
              {approvedPatterns.map((p: string) => (
                <span key={p} className="badge-emerald">{p}</span>
              ))}
            </div>
            <p className="mono text-[10px] text-slate-600">Auto-detected from your approval history</p>
          </div>
        )}

        {suppressedSources.length > 0 && (
          <div className="card p-4 space-y-3">
            <div className="flex items-center gap-2">
              <TrendingDown className="w-4 h-4 text-rose-400" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Suppressed sources</p>
            </div>
            <div className="flex gap-2 flex-wrap">
              {suppressedSources.map((s: string) => (
                <span key={s} className="badge-rose">{s}</span>
              ))}
            </div>
            <p className="mono text-[10px] text-slate-600">High rejection rate — ranked lower</p>
          </div>
        )}
      </div>

      {/* Quick feedback signals */}
      <div className="card p-4 sm:p-5 space-y-4">
        <div className="flex items-center gap-2">
          <div className="w-1 h-4 rounded-full bg-amber-400" />
          <p className="mono text-xs text-slate-400 uppercase tracking-widest">Quick feedback signals</p>
        </div>
        <p className="text-xs text-slate-500">
          Send a one-click signal to tune the scoring model immediately.
          The model remembers these preferences and adjusts future scores.
        </p>
        <div className="flex flex-wrap gap-2">
          {QUICK_FEEDBACK.map(fb => (
            <button
              key={fb.action}
              onClick={() => feedbackMut.mutate(fb.action)}
              disabled={feedbackMut.isPending}
              className="btn-ghost text-xs"
            >
              {fb.label}
            </button>
          ))}
        </div>
      </div>

      {/* Save reminder */}
      <div className="flex items-center justify-between p-3 rounded-lg bg-slate-800/40 border border-slate-700/50">
        <div className="flex items-center gap-2">
          <Info className="w-4 h-4 text-slate-500 flex-shrink-0" />
          <p className="text-xs text-slate-500">
            Changes to weights, tone, and filters are applied to the next scoring run.
            Existing scores will be recalculated on next pipeline trigger.
          </p>
        </div>
        <button onClick={() => saveMut.mutate()} disabled={saveMut.isPending || !totalOk} className="btn-primary text-xs flex-shrink-0 ml-3">
          <Save className="w-3.5 h-3.5" />
          {saveMut.isPending ? 'Saving...' : 'Save all'}
        </button>
      </div>
    </div>
  )
}