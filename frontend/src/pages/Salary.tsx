import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { pipelineApi } from '../lib/api'
import { DollarSign, TrendingUp, BookOpen } from 'lucide-react'

export default function SalaryPage() {
  const [searchParams] = useSearchParams()
  const [selectedId, setSelectedId] = useState(searchParams.get('appId') ?? '')
  const [activeId,   setActiveId]   = useState(searchParams.get('appId') ?? '')

  useEffect(() => {
    const id = searchParams.get('appId')
    if (id) { setSelectedId(id); setActiveId(id) }
  }, [searchParams])

  const { data: tracker } = useQuery({
    queryKey: ['tracker'],
    queryFn:  () => pipelineApi.tracker().then(r => r.data),
  })
  const allApps = Object.values(tracker ?? {}).flat() as any[]

  const { data, isLoading } = useQuery({
    queryKey: ['salary', activeId],
    queryFn:  () => pipelineApi.salaryInfo(activeId).then(r => r.data),
    enabled:  !!activeId,
  })

  return (
    <div className="p-6 space-y-6 max-w-2xl">
      <div>
        <h1 className="display text-2xl text-slate-100">Salary Negotiation</h1>
        <p className="mono text-xs text-slate-500 mt-1">Agent 14 · Market benchmarks · Counter-offer script · BATNA</p>
      </div>

      <div className="card p-5 space-y-3">
        <p className="mono text-[10px] text-slate-500 uppercase tracking-widest">Select Application</p>
        <div className="flex gap-2">
          <select className="input text-xs flex-1" value={selectedId} onChange={e => setSelectedId(e.target.value)}>
            <option value="">— Select an application —</option>
            {allApps.map((app: any) => (
              <option key={app.id} value={app.id}>
                {app.job?.title ?? 'Unknown'} @ {app.job?.company ?? '—'}
              </option>
            ))}
          </select>
          <button onClick={() => setActiveId(selectedId)} disabled={!selectedId || isLoading} className="btn-primary text-xs px-4">
            <DollarSign className="w-3.5 h-3.5" />
            {isLoading ? 'Loading…' : 'Get Data'}
          </button>
        </div>
      </div>

      {isLoading && (
        <div className="card p-10 flex justify-center">
          <div className="w-8 h-8 border-2 border-teal-500 border-t-transparent rounded-full animate-spin" />
        </div>
      )}

      {data && !isLoading && (
        <div className="space-y-5">
          {/* Market benchmarks */}
          <div className="card p-5 space-y-4">
            <div className="flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-emerald-400" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Market benchmarks ({data.currency})</p>
            </div>
            <div className="grid grid-cols-3 gap-4">
              {[
                { label: 'Market min',        val: data.market_min,       color: 'text-slate-300' },
                { label: 'Market median',      val: data.market_median,    color: 'text-teal-400' },
                { label: 'Recommended ask',    val: data.recommended_ask,  color: 'text-emerald-400' },
              ].map(s => (
                <div key={s.label} className="bg-slate-800 rounded-lg p-4 text-center">
                  <p className="mono text-[10px] text-slate-500 mb-2">{s.label}</p>
                  <p className={`text-2xl font-semibold ${s.color}`}>
                    ₹{((s.val ?? 0) / 100000).toFixed(0)}L
                  </p>
                </div>
              ))}
            </div>
          </div>

          {/* Counter-offer script */}
          <div className="card p-5 space-y-3">
            <div className="flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-violet-400" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Counter-offer script</p>
            </div>
            <div className="bg-slate-800/60 rounded-lg p-4 text-sm text-slate-300 leading-relaxed italic">
              "{data.counter_offer_script}"
            </div>
          </div>

          {/* BATNA */}
          <div className="card p-5 space-y-3">
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">BATNA notes</p>
            <p className="text-sm text-slate-300 leading-relaxed">{data.batna_notes}</p>
          </div>
        </div>
      )}
    </div>
  )
}