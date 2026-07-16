import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { authApi } from '../lib/api'
import { useAuthStore } from '../store'
import { Bot, ArrowRight, Eye, EyeOff } from 'lucide-react'
import toast from 'react-hot-toast'

export default function LoginPage() {
  const [email, setEmail]       = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [gdprConsent, setGdprConsent] = useState(false)
  const [showPwd, setShowPwd]   = useState(false)
  const [loading, setLoading]   = useState(false)
  const [mode, setMode]         = useState<'login' | 'register'>('login')
  const { setAuth }             = useAuthStore()
  const navigate                = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    // Client-side guard for GDPR checkbox on register
    if (mode === 'register' && !gdprConsent) {
      toast.error('Please accept the data consent to register')
      return
    }

    setLoading(true)
    try {
      const res = mode === 'login'
        ? await authApi.login(email, password)
        : await authApi.register(email, password, fullName || undefined, true)

      const { access_token, user_id, role } = res.data
      setAuth(access_token, { id: user_id, email, role })
      toast.success(mode === 'login' ? 'Welcome back!' : 'Account created!')
      navigate('/')
    } catch (err: any) {
      const detail = err.response?.data?.detail
      const msg = Array.isArray(detail)
        ? detail.map((d: any) => d.msg).join(', ')   // pydantic validation errors
        : detail ?? 'Authentication failed'
      toast.error(msg)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 overflow-y-auto">
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background: 'radial-gradient(ellipse 60% 50% at 50% 0%, rgba(45,212,191,0.06) 0%, transparent 70%)',
        }}
      />

      <div className="w-full max-w-sm relative my-auto">
        {/* Logo */}
        <div className="flex flex-col items-center gap-4 mb-10">
          <div className="relative">
            <div className="w-14 h-14 rounded-2xl bg-teal-500/15 border border-teal-500/30 flex items-center justify-center shadow-[0_0_30px_rgba(45,212,191,0.2)]">
              <Bot className="w-7 h-7 text-teal-400" />
            </div>
            <span className="absolute -top-1 -right-1 w-3 h-3 rounded-full bg-teal-400 shadow-[0_0_8px_rgba(45,212,191,1)]">
              <span className="ping absolute inline-flex h-full w-full rounded-full bg-teal-400 opacity-75" />
            </span>
          </div>
          <div className="text-center">
            <h1 className="display text-2xl text-slate-100">AI Job Copilot</h1>
            <p className="mono text-xs text-teal-500 mt-1">Autonomous · Local-first · Human-in-the-loop</p>
          </div>
        </div>

        {/* Card */}
        <div className="card p-6 shadow-[0_0_40px_rgba(0,0,0,0.5)]">
          {/* Mode toggle */}
          <div className="flex mb-6 bg-slate-800 rounded-lg p-1">
            {(['login', 'register'] as const).map(m => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={`flex-1 py-2 text-xs font-medium rounded-md transition-all duration-200
                  ${mode === m
                    ? 'bg-slate-900 text-teal-400 shadow-sm border border-slate-700'
                    : 'text-slate-500 hover:text-slate-300'
                  }`}
              >
                {m === 'login' ? 'Sign in' : 'Create account'}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">

            {/* Full name — register only */}
            {mode === 'register' && (
              <div>
                <p className="mono text-[10px] text-slate-500 mb-1.5 uppercase tracking-wider">
                  Full name <span className="text-slate-600">(optional)</span>
                </p>
                <input
                  type="text"
                  className="input"
                  placeholder="Jane Doe"
                  value={fullName}
                  onChange={e => setFullName(e.target.value)}
                  autoComplete="name"
                />
              </div>
            )}

            {/* Email */}
            <div>
              <p className="mono text-[10px] text-slate-500 mb-1.5 uppercase tracking-wider">Email</p>
              <input
                type="email"
                required
                className="input"
                placeholder="you@example.com"
                value={email}
                onChange={e => setEmail(e.target.value)}
                autoComplete="email"
              />
            </div>

            {/* Password */}
            <div>
              <p className="mono text-[10px] text-slate-500 mb-1.5 uppercase tracking-wider">
                Password {mode === 'register' && <span className="text-slate-600">(min 8 chars)</span>}
              </p>
              <div className="relative">
                <input
                  type={showPwd ? 'text' : 'password'}
                  required
                  minLength={mode === 'register' ? 8 : undefined}
                  className="input pr-10"
                  placeholder="••••••••"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                />
                <button
                  type="button"
                  onClick={() => setShowPwd(s => !s)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300"
                >
                  {showPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {/* GDPR consent — register only */}
            {mode === 'register' && (
              <div
                onClick={() => setGdprConsent(v => !v)}
                className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-all
                  ${gdprConsent
                    ? 'bg-teal-500/10 border-teal-500/40'
                    : 'bg-slate-800/50 border-slate-700 hover:border-slate-600'
                  }`}
              >
                <div className={`w-4 h-4 rounded border flex-shrink-0 mt-0.5 flex items-center justify-center transition-all
                  ${gdprConsent ? 'bg-teal-500 border-teal-500' : 'border-slate-500'}`}
                >
                  {gdprConsent && (
                    <svg className="w-3 h-3 text-white" viewBox="0 0 12 12" fill="none">
                      <path d="M2 6l3 3 5-5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  )}
                </div>
                <p className="mono text-[10px] text-slate-400 leading-relaxed select-none">
                  I consent to my data being stored locally for job search purposes (GDPR Article 6).
                  Your data never leaves your machine by default.
                </p>
              </div>
            )}

            <button
              type="submit"
              disabled={loading || (mode === 'register' && !gdprConsent)}
              className="btn-primary w-full justify-center py-3 mt-2 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {loading
                ? <div className="w-4 h-4 border-2 border-slate-950 border-t-transparent rounded-full animate-spin" />
                : <>
                    {mode === 'login' ? 'Enter command center' : 'Create account'}
                    <ArrowRight className="w-4 h-4" />
                  </>
              }
            </button>
          </form>
        </div>

        <p className="mono text-[10px] text-slate-700 text-center mt-6">
          Local-first · Your data never leaves your machine by default
        </p>
      </div>
    </div>
  )
}
