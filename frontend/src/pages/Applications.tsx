import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { appApi, pipelineApi } from '../lib/api'
import { FileText, Send, Eye, ChevronRight, Clock } from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'
import toast from 'react-hot-toast'

const STATUS_STYLES: Record<string, string> = {
  discovered:          'badge-slate',
  scored:              'badge-slate',
  draft_ready:         'badge-teal',
  pending_approval:    'badge-amber',
  approved:            'badge-teal',
  submitted:           'badge-violet',
  acknowledged:        'badge-violet',
  screening:           'badge-violet',
  interview_scheduled: 'badge-amber',
  offer_received:      'badge-emerald',
  accepted:            'badge-emerald',
  rejected:            'badge-rose',
  archived:            'badge-slate',
}

export default function ApplicationsPage() {
  const qc       = useQueryClient()
  const navigate = useNavigate()
  const [preview, setPreview]       = useState<any>(null)
  const [previewApp, setPreviewApp] = useState<any>(null)

  const { data, isLoading } = useQuery({
    queryKey: ['tracker'],
    queryFn:  () => pipelineApi.tracker().then(r => r.data),
  })

  const requestApprovalMut = useMutation({
    mutationFn: (appId: string) => appApi.requestApproval(appId),
    onSuccess: () => {
      toast.success('Moved to Pending Approval!')
      qc.invalidateQueries({ queryKey: ['tracker'] })
    },
    onError: (e: any) => toast.error(e.response?.data?.detail ?? 'Failed'),
  })

  const previewMut = useMutation({
    mutationFn: (appId: string) => appApi.previewEmail(appId).then(r => r.data),
    onSuccess:  (d) => setPreview(d),
    onError:    () => toast.error('Could not load preview'),
  })

  const grouped: Record<string, any[]> = data ?? {}
  const all = Object.values(grouped).flat()
  all.sort((a, b) => new Date(b.created_at ?? 0).getTime() - new Date(a.created_at ?? 0).getTime())

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div>
        <h1 className="display text-xl sm:text-2xl text-slate-100">All Applications</h1>
        <p className="mono text-xs text-slate-500 mt-1">{all.length} total across all stages</p>
      </div>

      <div className="space-y-3">
        {isLoading
          ? Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="card p-4 space-y-2 animate-pulse">
                <div className="skeleton h-4 w-3/4 rounded" />
                <div className="skeleton h-3 w-1/2 rounded" />
              </div>
            ))
          : all.length === 0
            ? (
              <div className="card p-12 flex flex-col items-center gap-3 text-center">
                <FileText className="w-10 h-10 text-slate-700" />
                <p className="text-sm text-slate-500">No applications yet</p>
                <p className="mono text-[10px] text-slate-600">Discover jobs and click Start Applying</p>
              </div>
            )
            : all.map((app: any) => (
              <div key={app.id} className="card p-4 hover:border-slate-700 transition-colors">
                {/* Top row — title + status */}
                <div className="flex items-start justify-between gap-3 mb-2">
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-semibold text-slate-200 truncate">
                      {app.job?.title ?? 'Application'}
                    </p>
                    <p className="text-xs text-slate-500 truncate mt-0.5">{app.job?.company ?? '—'}</p>
                  </div>
                  <span className={`${STATUS_STYLES[app.status] ?? 'badge-slate'} flex-shrink-0`}>
                    {(app.status ?? '').replace(/_/g, ' ')}
                  </span>
                </div>

                {/* Meta row */}
                <div className="flex items-center gap-2 text-[10px] mono text-slate-600 mb-3">
                  <Clock className="w-3 h-3 flex-shrink-0" />
                  <span>{app.created_at ? formatDistanceToNow(new Date(app.created_at), { addSuffix: true }) : '—'}</span>
                  {app.email_subject && (
                    <>
                      <span className="text-slate-700">·</span>
                      <span className="truncate">{app.email_subject}</span>
                    </>
                  )}
                </div>

                {/* Actions row — inline on desktop, stacked on very small */}
                <div className="flex items-center gap-2 flex-wrap">
                  <button
                    onClick={() => { setPreviewApp(app); previewMut.mutate(app.id) }}
                    className="btn-ghost text-xs py-1.5 px-3"
                  >
                    <Eye className="w-3.5 h-3.5" /> Preview
                  </button>

                  {app.status === 'draft_ready' && (
                    <button
                      onClick={() => requestApprovalMut.mutate(app.id)}
                      disabled={requestApprovalMut.isPending}
                      className="btn-primary text-xs py-1.5 px-3"
                    >
                      <Send className="w-3.5 h-3.5" />
                      {requestApprovalMut.isPending ? 'Sending…' : 'Request Approval'}
                    </button>
                  )}

                  {app.status === 'pending_approval' && (
                    <button
                      onClick={() => navigate('/approvals')}
                      className="btn-ghost text-xs py-1.5 px-3 text-amber-400 hover:text-amber-300"
                    >
                      <ChevronRight className="w-3.5 h-3.5" /> Review
                    </button>
                  )}
                </div>
              </div>
            ))
        }
      </div>

      {/* Email Preview Modal */}
      {preview && (
        <div
          className="fixed inset-0 z-50 flex items-end sm:items-center justify-center"
          style={{ background: 'rgba(0,0,0,0.8)' }}
          onClick={() => setPreview(null)}
        >
          <div
            className="card w-full sm:max-w-2xl max-h-[85vh] overflow-y-auto p-4 sm:p-6 space-y-4 rounded-t-2xl sm:rounded-xl"
            onClick={e => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <p className="display text-lg text-slate-100">Email Draft Preview</p>
              <button onClick={() => setPreview(null)} className="btn-ghost text-xs py-1 px-2">Close</button>
            </div>

            <div className="space-y-1">
              <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Subject</p>
              <p className="text-sm text-slate-200 font-medium">{preview.subject ?? '—'}</p>
            </div>

            {preview.recruiter_email && (
              <div className="space-y-1">
                <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">To</p>
                <p className="text-sm text-slate-300">{preview.recruiter_email}</p>
              </div>
            )}

            <div className="space-y-1">
              <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Body</p>
              <div className="bg-slate-800/60 rounded-lg p-4 text-sm text-slate-300 whitespace-pre-wrap leading-relaxed">
                {preview.body ?? '—'}
              </div>
            </div>

            <div className="flex items-center gap-3 pt-2 border-t border-slate-800">
              <span className={STATUS_STYLES[preview.status] ?? 'badge-slate'}>
                {(preview.status ?? '').replace(/_/g, ' ')}
              </span>
              {previewApp?.status === 'draft_ready' && (
                <button
                  onClick={() => { requestApprovalMut.mutate(previewApp.id); setPreview(null) }}
                  className="btn-primary text-xs ml-auto"
                >
                  <Send className="w-3.5 h-3.5" /> Request Approval
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
