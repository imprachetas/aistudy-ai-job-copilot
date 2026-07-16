import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { pipelineApi } from '../lib/api'
import { Clock, AlertTriangle, CheckCircle2, XCircle, Loader2, BookOpen, DollarSign } from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'
import toast from 'react-hot-toast'

const COLUMNS = [
  { key: 'submitted',           label: 'Submitted',    color: 'text-teal-400',    bg: 'border-teal-500/20' },
  { key: 'acknowledged',        label: 'Acknowledged', color: 'text-violet-400',  bg: 'border-violet-500/20' },
  { key: 'screening',           label: 'Screening',    color: 'text-blue-400',    bg: 'border-blue-500/20' },
  { key: 'interview_scheduled', label: 'Interview',    color: 'text-amber-400',   bg: 'border-amber-500/20' },
  { key: 'offer_received',      label: 'Offer',        color: 'text-emerald-400', bg: 'border-emerald-500/20' },
  { key: 'accepted',            label: 'Accepted',     color: 'text-emerald-400', bg: 'border-emerald-500/20' },
  { key: 'rejected',            label: 'Rejected',     color: 'text-rose-400',    bg: 'border-rose-500/20' },
]

const STATUS_ICON: Record<string, any> = {
  submitted:           Loader2,
  acknowledged:        Clock,
  screening:           Clock,
  interview_scheduled: AlertTriangle,
  offer_received:      CheckCircle2,
  accepted:            CheckCircle2,
  rejected:            XCircle,
}

function KanbanCard({ app, onStatusUpdate }: { app: any; onStatusUpdate: (id: string, status: string) => void }) {
  const Icon     = STATUS_ICON[app.status] ?? Clock
  const navigate = useNavigate()

  return (
    <div className="card-hover p-3 space-y-2 group">
      <div className="flex items-start justify-between gap-2">
        <div className="flex-1 min-w-0">
          <p className="text-xs font-medium text-slate-200 truncate">{app.job?.title ?? 'Application'}</p>
          <p className="mono text-[10px] text-slate-500 truncate">{app.job?.company ?? ''}</p>
        </div>
        <Icon className="w-3.5 h-3.5 text-slate-500 flex-shrink-0 mt-0.5" />
      </div>

      {app.created_at && (
        <p className="mono text-[10px] text-slate-600">
          {formatDistanceToNow(new Date(app.created_at), { addSuffix: true })}
        </p>
      )}

      {app.interview_date && (
        <div className="badge-amber text-[10px] flex items-center gap-1">
          <Clock className="w-2.5 h-2.5" />
          {new Date(app.interview_date).toLocaleDateString()}
        </div>
      )}

      {app.offer_amount && (
        <div className="badge-emerald text-[10px]">
          ₹{(app.offer_amount / 100000).toFixed(0)} LPA
        </div>
      )}

      {/* Action buttons — visible on hover */}
      <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity pt-1">
        <button
          onClick={() => navigate(`/interview?appId=${app.id}`)}
          className="btn-ghost text-[10px] py-0.5 px-1.5 flex-1 justify-center"
          title="Interview Prep"
        >
          <BookOpen className="w-3 h-3" />
          Prep
        </button>
        <button
          onClick={() => navigate(`/salary?appId=${app.id}`)}
          className="btn-ghost text-[10px] py-0.5 px-1.5 flex-1 justify-center"
          title="Salary Info"
        >
          <DollarSign className="w-3 h-3" />
          Salary
        </button>
      </div>

      {/* Status updater */}
      <select
        className="w-full bg-slate-800 border border-slate-700 rounded text-[10px] text-slate-400 px-2 py-1 font-mono
          focus:outline-none focus:border-teal-500/40 cursor-pointer opacity-0 group-hover:opacity-100 transition-opacity"
        value={app.status}
        onChange={e => onStatusUpdate(app.id, e.target.value)}
        onClick={e => e.stopPropagation()}
      >
        {COLUMNS.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
        <option value="archived">Archive</option>
      </select>
    </div>
  )
}

export default function TrackerPage() {
  const qc = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: ['tracker'],
    queryFn:  () => pipelineApi.tracker().then(r => r.data),
  })

  const { data: analytics } = useQuery({
    queryKey: ['analytics', 30],
    queryFn:  () => pipelineApi.analytics(30).then(r => r.data),
  })

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      pipelineApi.updateStatus(id, { status }),
    onSuccess: () => {
      toast.success('Status updated')
      qc.invalidateQueries({ queryKey: ['tracker'] })
    },
    onError: () => toast.error('Update failed'),
  })

  const grouped: Record<string, any[]> = data ?? {}

  return (
    <div className="p-4 md:p-6 space-y-4 md:space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div>
          <h1 className="display text-2xl text-slate-100">Application Tracker</h1>
          <p className="mono text-xs text-slate-500 mt-1">Agent 15 · Hover a card to update status or open interview prep</p>
        </div>
        {analytics && (
          <div className="flex gap-4">
            <div className="text-right">
              <p className="stat-number text-teal-400">{analytics.total_applications}</p>
              <p className="stat-label">total</p>
            </div>
            <div className="text-right">
              <p className="stat-number text-emerald-400">{Math.round((analytics.response_rate ?? 0) * 100)}%</p>
              <p className="stat-label">response</p>
            </div>
            <div className="text-right">
              <p className="stat-number text-amber-400">{analytics.applications_this_week}</p>
              <p className="stat-label">this week</p>
            </div>
          </div>
        )}
      </div>

      {/* Kanban */}
      <div className="flex gap-3 overflow-x-auto pb-4 -mx-4 px-4 md:mx-0 md:px-0 snap-x snap-mandatory">
        {COLUMNS.map(col => {
          const apps = grouped[col.key] ?? []
          return (
            <div key={col.key} className="flex-shrink-0 w-44 md:w-52 snap-start">
              <div className="flex items-center justify-between mb-3 px-1">
                <span className={`mono text-[10px] uppercase tracking-wider font-semibold ${col.color}`}>
                  {col.label}
                </span>
                <span className={`badge text-[10px] ${col.bg} ${col.color} border`}>{apps.length}</span>
              </div>
              <div className="space-y-2 min-h-[200px]">
                {isLoading
                  ? <div className="skeleton h-20 w-full rounded-xl" />
                  : apps.length === 0
                    ? <div className={`rounded-xl border-2 border-dashed ${col.bg} h-20 flex items-center justify-center`}>
                        <p className={`mono text-[10px] ${col.color} opacity-40`}>empty</p>
                      </div>
                    : apps.map((app: any) => (
                        <KanbanCard
                          key={app.id}
                          app={app}
                          onStatusUpdate={(id, status) => statusMut.mutate({ id, status })}
                        />
                      ))
                }
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
