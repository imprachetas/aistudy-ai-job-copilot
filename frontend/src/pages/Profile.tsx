import { useCallback, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { ingestionApi, profileApi } from '../lib/api'
import api from '../lib/api'
import { useDropzone } from 'react-dropzone'
import {
  Upload, Link2, RefreshCw, User, Code2, Briefcase,
  CheckCircle, AlertCircle, Plus, X, FileText, Download, Eye,
} from 'lucide-react'
import toast from 'react-hot-toast'

async function downloadResume(resumeId: string, format: 'txt' | 'pdf', label: string) {
  const token = localStorage.getItem('access_token')
  const url   = `/api/v1/ingestion/resume/${resumeId}/download/${format}`
  try {
    const res  = await fetch(url, { headers: { Authorization: `Bearer ${token}` } })
    if (!res.ok) throw new Error(`Server returned ${res.status}`)
    const blob = await res.blob()
    const href = URL.createObjectURL(blob)
    const a    = document.createElement('a')
    a.href     = href
    a.download = `resume_${label.replace(/[^a-z0-9]/gi, '_')}.${format}`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(href)
  } catch (e) {
    alert('Download failed — please try again')
  }
}

async function viewResume(resumeId: string) {
  const token = localStorage.getItem('access_token')
  const url   = `/api/v1/ingestion/resume/${resumeId}/view`
  const res   = await fetch(url, { headers: { Authorization: `Bearer ${token}` } })
  if (!res.ok) { alert('Could not load resume'); return }
  const text  = await res.text()
  const win   = window.open('', '_blank')
  if (win) {
    win.document.write(`<pre style="font-family:monospace;padding:2rem;white-space:pre-wrap">${text.replace(/</g,'&lt;')}</pre>`)
    win.document.title = 'Resume Preview'
  }
}

function SkillChip({ name, confidence, onRemove }: {
  name: string; confidence: number; onRemove?: () => void
}) {
  const color = confidence >= 0.8 ? 'badge-teal' : confidence >= 0.6 ? 'badge-amber' : 'badge-slate'
  return (
    <div className={`${color} flex items-center gap-1.5 group`}>
      <span>{name}</span>
      <span className="opacity-60 text-[9px]">{Math.round(confidence * 100)}%</span>
      {onRemove && (
        <button onClick={onRemove} className="opacity-0 group-hover:opacity-100 transition-opacity ml-0.5">
          <X className="w-2.5 h-2.5" />
        </button>
      )}
    </div>
  )
}

function DropZone({ onFile }: { onFile: (f: File) => void }) {
  const [dragOver, setDragOver] = useState(false)
  const onDrop = useCallback((accepted: File[]) => {
    if (accepted[0]) onFile(accepted[0])
  }, [onFile])
  const { getRootProps, getInputProps } = useDropzone({
    onDrop, accept: {
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
    },
    maxFiles: 1,
    onDragEnter: () => setDragOver(true),
    onDragLeave: () => setDragOver(false),
  })

  return (
    <div
      {...getRootProps()}
      className={`border-2 border-dashed rounded-xl p-10 flex flex-col items-center gap-4 cursor-pointer
        transition-all duration-200 text-center
        ${dragOver
          ? 'border-teal-400 bg-teal-500/10 shadow-[0_0_30px_rgba(45,212,191,0.15)]'
          : 'border-slate-700 hover:border-teal-500/50 hover:bg-slate-800/30'
        }`}
    >
      <input {...getInputProps()} />
      <div className={`p-4 rounded-full ${dragOver ? 'bg-teal-500/20' : 'bg-slate-800'}`}>
        <Upload className={`w-6 h-6 ${dragOver ? 'text-teal-400' : 'text-slate-500'}`} />
      </div>
      <div>
        <p className="text-sm text-slate-300 font-medium">Drop your resume here</p>
        <p className="mono text-[10px] text-slate-500 mt-1">PDF or DOCX · Agent 1 parses automatically</p>
      </div>
      <span className="badge-teal">Browse files</span>
    </div>
  )
}

export default function ProfilePage() {
  const [linkedInUrl, setLinkedInUrl] = useState('')
  const [newSkill, setNewSkill] = useState('')
  const qc = useQueryClient()

  const { data: profile, isLoading } = useQuery({
    queryKey: ['profile'],
    queryFn:  () => profileApi.get().then(r => r.data),
    retry: false,
  })

  const { data: versionsData = [] } = useQuery({
    queryKey: ['resume-versions'],
    queryFn:  () => ingestionApi.resumeVersions().then(r => r.data),
  })

  const uploadMut = useMutation({
    mutationFn: (file: File) => ingestionApi.uploadResume(file),
    onSuccess:  () => {
      toast.success('Resume parsed by Agent 1')
      qc.invalidateQueries({ queryKey: ['resume-versions'] })
      qc.invalidateQueries({ queryKey: ['profile'] })
    },
    onError: () => toast.error('Upload failed'),
  })

  const linkedInMut = useMutation({
    mutationFn: () => ingestionApi.scrapeLinkedIn(linkedInUrl),
    onSuccess:  () => {
      toast.success('LinkedIn scraped by Agent 2')
      qc.invalidateQueries({ queryKey: ['profile'] })
    },
    onError: () => toast.error('LinkedIn scraping failed — try manual export'),
  })

  const buildMut = useMutation({
    mutationFn: () => profileApi.build(),
    onSuccess:  () => {
      toast.success('Profile built by Agent 3')
      qc.invalidateQueries({ queryKey: ['profile'] })
    },
    onError: () => toast.error('Profile build failed'),
  })

  const updateMut = useMutation({
    mutationFn: (data: object) => profileApi.update(data),
    onSuccess:  () => {
      toast.success('Profile updated')
      qc.invalidateQueries({ queryKey: ['profile'] })
    },
  })

  const handleAddSkill = () => {
    if (!newSkill.trim() || !profile) return
    const skills = [...(profile.skills ?? []), { name: newSkill.trim(), confidence: 0.8, years: null }]
    updateMut.mutate({ skills })
    setNewSkill('')
  }

  const handleRemoveSkill = (idx: number) => {
    if (!profile) return
    const skills = profile.skills.filter((_: any, i: number) => i !== idx)
    updateMut.mutate({ skills })
  }

  const seniorityColors: Record<string, string> = {
    junior:    'badge-slate',
    mid:       'badge-teal',
    senior:    'badge-violet',
    lead:      'badge-amber',
    principal: 'badge-rose',
  }

  return (
    <div className="p-6 space-y-6 max-w-4xl">
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div>
          <h1 className="display text-2xl text-slate-100">My Profile</h1>
          <p className="mono text-xs text-slate-500 mt-1">Agents 1 · 2 · 3 — Resume · LinkedIn · Profile Builder</p>
        </div>
        {profile && (
          <button onClick={() => buildMut.mutate()} disabled={buildMut.isPending} className="btn-ghost text-xs">
            <RefreshCw className={`w-3.5 h-3.5 ${buildMut.isPending ? 'animate-spin' : ''}`} />
            Rebuild profile
          </button>
        )}
      </div>

      {/* Status bar */}
      {profile ? (
        <div className="card p-3 sm:p-4 flex flex-wrap items-center gap-3 sm:gap-6">
          <div className="flex items-center gap-2 flex-wrap">
            <CheckCircle className="w-4 h-4 text-emerald-400" />
            <span className="text-xs text-slate-300">Profile ready</span>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <div className={seniorityColors[profile.seniority_level ?? 'mid']}>
              {profile.seniority_level ?? 'Unknown level'}
            </div>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <Briefcase className="w-3.5 h-3.5 text-teal-400" />
            <span className="mono text-xs text-teal-400">{profile.total_years_exp ?? 0} yrs exp</span>
          </div>
          <div className="flex flex-wrap gap-1 ml-auto">
            {(profile.domains ?? []).map((d: string) => (
              <span key={d} className="badge-teal text-[10px]">{d}</span>
            ))}
          </div>
        </div>
      ) : (
        <div className="card p-4 flex items-center gap-3">
          <AlertCircle className="w-4 h-4 text-amber-400 flex-shrink-0" />
          <p className="text-xs text-slate-400">No profile yet. Upload your resume to get started.</p>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Resume upload */}
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <div className="w-1 h-4 rounded-full bg-teal-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Agent 1 — Resume</p>
          </div>
          {uploadMut.isPending ? (
            <div className="card p-10 flex flex-col items-center gap-4">
              <div className="w-8 h-8 border-2 border-teal-500 border-t-transparent rounded-full animate-spin" />
              <p className="mono text-xs text-teal-400">Parsing resume…</p>
            </div>
          ) : (
            <DropZone onFile={(f) => uploadMut.mutate(f)} />
          )}
        </div>

        {/* LinkedIn */}
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <div className="w-1 h-4 rounded-full bg-violet-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Agent 2 — LinkedIn</p>
          </div>
          <div className="card p-5 space-y-4">
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Link2 className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500" />
                <input
                  className="input pl-8 text-xs"
                  placeholder="https://linkedin.com/in/yourprofile"
                  value={linkedInUrl}
                  onChange={e => setLinkedInUrl(e.target.value)}
                />
              </div>
              <button
                onClick={() => linkedInMut.mutate()}
                disabled={linkedInMut.isPending || !linkedInUrl}
                className="btn-primary text-xs px-3"
              >
                {linkedInMut.isPending ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : 'Scrape'}
              </button>
            </div>
            {profile?.linkedin_url && (
              <div className="flex items-center gap-2 px-3 py-2 bg-slate-800 rounded-lg">
                <CheckCircle className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />
                <p className="mono text-[10px] text-slate-400 truncate">{profile.linkedin_url}</p>
              </div>
            )}
            <p className="mono text-[10px] text-slate-600">
              If scraping is blocked, use <span className="text-teal-500">manual export</span> from LinkedIn settings
            </p>
          </div>
        </div>
      </div>

      {/* Skills */}
      {profile && (
        <div className="card p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Code2 className="w-4 h-4 text-teal-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Skills</p>
            <span className="badge-slate ml-auto">{profile.skills?.length ?? 0} skills</span>
          </div>
          <div className="flex flex-wrap gap-1.5 sm:gap-2">
            {(profile.skills ?? []).map((s: any, i: number) => (
              <SkillChip key={i} name={s.name} confidence={s.confidence} onRemove={() => handleRemoveSkill(i)} />
            ))}
          </div>
          <div className="flex gap-2">
            <input
              className="input text-xs flex-1"
              placeholder="Add skill…"
              value={newSkill}
              onChange={e => setNewSkill(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleAddSkill()}
            />
            <button onClick={handleAddSkill} disabled={!newSkill.trim()} className="btn-ghost text-xs px-3">
              <Plus className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Experience */}
      {profile?.experience && profile.experience.length > 0 && (
        <div className="card p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Briefcase className="w-4 h-4 text-violet-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Experience</p>
          </div>
          <div className="space-y-3">
            {profile.experience.map((exp: any, i: number) => (
              <div key={i} className="p-3 rounded-lg bg-slate-800/50">
                <div className="flex items-start justify-between gap-3 mb-1">
                  <div className="flex-1" style={{minWidth:0, overflow:'hidden'}}>
                    <p className="text-sm text-slate-200 font-medium"
                       style={{wordBreak:'break-word', overflowWrap:'break-word', whiteSpace:'normal'}}>
                      {exp.role}
                    </p>
                    <p className="text-xs text-slate-500 mt-0.5"
                       style={{wordBreak:'break-word', overflowWrap:'break-word'}}>
                      {exp.company}
                    </p>
                  </div>
                  <div className="flex-shrink-0 text-right">
                    <span className="badge-slate text-[10px]">{exp.years} yrs</span>
                  </div>
                </div>
                {exp.domain && (
                  <p className="mono text-[10px] text-slate-600">{exp.domain}</p>
                )}
                {exp.description && (
                  <p className="text-xs text-slate-600 leading-relaxed mt-1"
                     style={{wordBreak:'break-word', overflowWrap:'break-word', display:'-webkit-box',
                             WebkitLineClamp:2, WebkitBoxOrient:'vertical', overflow:'hidden'}}>
                    {exp.description}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* User prefs */}
      {profile && (
        <div className="card p-5">
          <div className="flex items-center gap-2 mb-4">
            <User className="w-4 h-4 text-amber-400" />
            <p className="mono text-xs text-slate-400 uppercase tracking-widest">Job Preferences</p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {[
              { label: 'Expected salary (LPA)', key: 'expected_salary_lpa', type: 'number', placeholder: '30' },
              { label: 'Preferred location',    key: 'preferred_location',  type: 'text',   placeholder: 'Bangalore / Remote' },
              { label: 'Seniority target',      key: 'seniority_target',    type: 'text',   placeholder: 'Senior / Lead' },
              { label: 'Target domains',        key: 'target_domains',      type: 'text',   placeholder: 'BFSI, Fintech' },
            ].map(f => (
              <div key={f.key}>
                <p className="mono text-[10px] text-slate-500 mb-1.5">{f.label}</p>
                <input
                  className="input text-xs"
                  type={f.type}
                  placeholder={f.placeholder}
                  defaultValue={profile.preferences?.[f.key] ?? ''}
                  onBlur={e => updateMut.mutate({ preferences: { ...profile.preferences, [f.key]: e.target.value } })}
                />
              </div>
            ))}
          </div>
        </div>
      )}


      {/* Resume Versions — bottom of page */}
{/* Resume Versions */}
        <div className="space-y-3">
            <div className="flex items-center gap-2">
              <div className="w-1 h-4 rounded-full bg-slate-400" />
              <p className="mono text-xs text-slate-400 uppercase tracking-widest">Resume Versions</p>
            </div>
            <div className="space-y-2">
              {versionsData.length === 0 ? (
                <div className="card p-4 text-center">
                  <p className="text-xs text-slate-500">No resumes yet — upload one above</p>
                </div>
              ) : versionsData.map((r: any) => (
                <div key={r.id} className="card p-3 space-y-3">
                  <div className="p-2 rounded-lg bg-slate-800">
                    <FileText className="w-4 h-4 text-slate-400" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-slate-200 font-medium">
                      v{r.version} — {r.label}
                    </p>
                    <p className="mono text-[10px] text-slate-500 mt-0.5">
                      {r.created_for_job_id ? 'Customised for job' : 'Original upload'}
                      {r.keyword_changes?.length > 0 && ` · ${r.keyword_changes.length} keywords added`}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {/* View in browser */}
                    <button
                      onClick={() => viewResume(r.id)}
                      className="btn-ghost text-xs py-1.5 px-3"
                      title="View resume text"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      View
                    </button>
                    <button
                      onClick={() => downloadResume(r.id, 'txt', r.label)}
                      className="btn-ghost text-xs py-1.5 px-3"
                      title="Download as text file"
                    >
                      <Download className="w-3.5 h-3.5" />
                      TXT
                    </button>
                    <button
                      onClick={() => downloadResume(r.id, 'pdf', r.label)}
                      className="btn-primary text-xs py-1.5 px-3"
                      title="Download as PDF"
                    >
                      <Download className="w-3.5 h-3.5" />
                      PDF
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

    </div>
  )
}