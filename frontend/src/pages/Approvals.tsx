import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { appApi } from '../lib/api'
import {
  CheckCircle, X, Edit3, FileText, Mail, MessageSquare,
  AlertCircle, Clock, ChevronDown, ChevronUp,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { formatDistanceToNow } from 'date-fns'

function Section({ title, icon: Icon, children, color = 'teal' }: {
  title: string; icon: any; children: React.ReactNode; color?: string
}) {
  const [open, setOpen] = useState(true)
  const colors: Record<string, string> = {
    teal: 'text-teal-400 border-teal-500/30',
    violet: 'text-violet-400 border-violet-500/30',
    amber: 'text-amber-400 border-amber-500/30',
  }
  return (
    <div className={`card overflow-hidden border ${colors[color]?.split(' ')[1] ?? 'border-slate-700'}`}>
      <button
        onClick={() => setOpen(o => !o)}
        className="flex items-center justify-between w-full p-4 hover:bg-slate-800/40 transition-colors"
      >
        <div className="flex items-center gap-2">
          <Icon className={`w-4 h-4 ${colors[color]?.split(' ')[0]}`} />
          <span className="mono text-xs text-slate-300 uppercase tracking-widest">{title}</span>
        </div>
        {open ? <ChevronUp className="w-4 h-4 text-slate-500" /> : <ChevronDown className="w-4 h-4 text-slate-500" />}
      </button>
      {open && <div className="px-4 pb-4">{children}</div>}
    </div>
  )
}

function ApprovalDetail({ app }: { app: any }) {
  const [rejectReason, setRejectReason] = useState('')
  const [showReject, setShowReject] = useState(false)
  const qc = useQueryClient()

  const { data: preview } = useQuery({
    queryKey: ['email-preview', app.id],
    queryFn:  () => appApi.previewEmail(app.id).then(r => r.data),
  })

  const approveMut = useMutation({
    mutationFn: () => appApi.approve(app.id),
    onSuccess:  () => {
      toast.success('Approved! Submitting application…')
      qc.invalidateQueries({ queryKey: ['approvals'] })
    },
    onError: () => toast.error('Approval failed'),
  })

  const rejectMut = useMutation({
    mutationFn: () => appApi.reject(app.id, { reason: rejectReason, learn: true }),
    onSuccess:  () => {
      toast.success('Application rejected and archived')
      qc.invalidateQueries({ queryKey: ['approvals'] })
    },
    onError: () => toast.error('Rejection failed'),
  })

  return (
    <div className="space-y-4 animate-slide-up">
      {/* Email draft */}
      <Section title="Application email" icon={Mail} color="teal">
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <span className="mono text-[10px] text-slate-500">To:</span>
            <span className="mono text-xs text-slate-300">{preview?.recruiter_email ?? app.recruiter_email ?? '—'}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="mono text-[10px] text-slate-500">Subject:</span>
            <span className="text-xs text-slate-200">{preview?.subject ?? app.email_subject ?? '—'}</span>
          </div>
          <div className="bg-slate-800 rounded-lg p-4 mt-2">
            <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-wrap">
              {preview?.body ?? app.email_draft ?? 'Loading preview…'}
            </p>
          </div>
        </div>
      </Section>

      {/* Resume version */}
      <Section title="Customised resume" icon={FileText} color="violet">
        <div className="flex items-center gap-3 p-3 bg-slate-800 rounded-lg">
          <FileText className="w-8 h-8 text-violet-400 flex-shrink-0" />
          <div>
            <p className="text-xs text-slate-200">Resume v{app.resume?.version ?? 1}</p>
            <p className="mono text-[10px] text-slate-500">Customised for this role · Encrypted at rest</p>
          </div>
          <span className="badge-violet ml-auto">Ready</span>
        </div>
      </Section>

      {/* Outreach */}
      {app.outreach_msg_id && (
        <Section title="Recruiter outreach" icon={MessageSquare} color="amber">
          <p className="text-xs text-slate-400">LinkedIn InMail draft attached</p>
        </Section>
      )}

      {/* Decision */}
      <div className="card p-4 bg-slate-900/80 border-slate-700">
        <p className="mono text-[10px] text-slate-500 uppercase tracking-widest mb-4">Your decision</p>
        {!showReject ? (
          <div className="flex gap-3">
            <button
              onClick={() => approveMut.mutate()}
              disabled={approveMut.isPending}
              className="btn-primary flex-1 justify-center py-3"
            >
              <CheckCircle className="w-4 h-4" />
              {approveMut.isPending ? 'Submitting…' : 'Approve & Submit'}
            </button>
            <button
              onClick={() => setShowReject(true)}
              className="btn-danger py-3 px-6"
            >
              <X className="w-4 h-4" /> Reject
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            <div>
              <p className="mono text-[10px] text-slate-500 mb-2">Reason (helps the AI learn)</p>
              <textarea
                className="input h-20 resize-none text-xs"
                placeholder="e.g. salary too low, not the right domain, overqualified…"
                value={rejectReason}
                onChange={e => setRejectReason(e.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => rejectMut.mutate()}
                disabled={rejectMut.isPending}
                className="btn-danger flex-1 justify-center"
              >
                {rejectMut.isPending ? 'Archiving…' : 'Confirm reject'}
              </button>
              <button onClick={() => setShowReject(false)} className="btn-ghost">Cancel</button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

function AppItem({ app, selected, onClick }: { app: any; selected: boolean; onClick: () => void }) {
  return (
    <div
      onClick={onClick}
      className={`p-4 rounded-xl border cursor-pointer transition-all
        ${selected
          ? 'bg-amber-500/8 border-amber-500/40'
          : 'bg-slate-900 border-slate-800 hover:border-amber-500/20'
        }`}
    >
      <div className="flex items-start gap-3">
        <div className="p-2 rounded-lg bg-amber-500/10 flex-shrink-0">
          <AlertCircle className="w-4 h-4 text-amber-400" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-slate-100 truncate">
            {app.job?.title ?? `Application ${app.id.slice(0,8)}`}
          </p>
          <p className="text-xs text-slate-500 truncate">{app.job?.company ?? ''}</p>
        </div>
      </div>
      <div className="flex items-center gap-2 mt-3">
        <span className="badge-amber text-[10px]">Awaiting approval</span>
        {app.approval_notified_at && (
          <span className="mono text-[10px] text-slate-600 flex items-center gap-1 ml-auto">
            <Clock className="w-2.5 h-2.5" />
            {formatDistanceToNow(new Date(app.approval_notified_at), { addSuffix: true })}
          </span>
        )}
      </div>
    </div>
  )
}

export default function ApprovalsPage() {
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const { data, isLoading } = useQuery({
    queryKey: ['approvals'],
    queryFn:  () => appApi.pendingApprovals().then(r => r.data),
    refetchInterval: 30000,
  })

  const apps = Array.isArray(data) ? data : []
  const selected = apps.find((a: any) => a.id === selectedId)

  // Auto-select first app on mobile for better UX
  const firstApp = apps[0]

  return (
    <div className="flex flex-col lg:flex-row h-full overflow-auto lg:overflow-hidden">
      {/* Left — list */}
      <div className="w-full lg:w-[340px] flex-shrink-0 lg:border-r border-slate-800 flex flex-col">
        <div className="p-5 border-b border-slate-800">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="display text-lg text-slate-100">Pending Approval</h1>
              <p className="mono text-[10px] text-slate-500 mt-1">Review before submission</p>
            </div>
            {apps.length > 0 && (
              <span className="badge-amber text-sm font-semibold">{apps.length}</span>
            )}
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {isLoading
            ? Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="card p-4 space-y-2">
                  <div className="skeleton h-4 w-3/4" /><div className="skeleton h-3 w-1/2" />
                </div>
              ))
            : apps.length === 0
              ? <div className="flex flex-col items-center justify-center py-16 gap-3">
                  <div className="p-4 rounded-full bg-slate-800">
                    <CheckCircle className="w-6 h-6 text-emerald-400" />
                  </div>
                  <p className="text-sm text-slate-400 text-center">All clear!</p>
                  <p className="mono text-[10px] text-slate-600 text-center">No pending approvals</p>
                </div>
              : apps.map((a: any) => (
                  <AppItem key={a.id} app={a} selected={a.id === selectedId} onClick={() => setSelectedId(a.id)} />
                ))
          }
        </div>
      </div>

      {/* Right — detail */}
      <div className="flex-1 overflow-y-auto p-3 sm:p-6">
        {(selected || firstApp) ? (
          <ApprovalDetail app={selected ?? firstApp} />
        ) : (
          <div className="hidden lg:flex flex-col items-center justify-center h-full gap-4 text-center">
            <div className="p-4 rounded-full border-2 border-slate-800">
              <Edit3 className="w-8 h-8 text-slate-700" />
            </div>
            <div>
              <p className="text-slate-500 text-sm">Select an application to review</p>
              <p className="mono text-[10px] text-slate-600 mt-1">Email draft · resume · cover letter</p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
