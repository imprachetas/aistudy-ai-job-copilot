import { useState, useEffect } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import api from '../lib/api'
import {
  CheckCircle, XCircle, Loader2, Eye, EyeOff,
  Bot, Mail, Clock, Zap, Globe, Send, TestTube,
  RefreshCw, ChevronDown, ChevronUp,
} from 'lucide-react'
import toast from 'react-hot-toast'

const configApi = {
  get:             () => api.get('/api/v1/config/'),
  status:          () => api.get('/api/v1/config/status'),
  updateLlm:       (d: object) => api.patch('/api/v1/config/llm', d),
  updateTelegram:  (d: object) => api.patch('/api/v1/config/telegram', d),
  updateApp:       (d: object) => api.patch('/api/v1/config/app', d),
  updateScheduler: (d: object) => api.patch('/api/v1/config/scheduler', d),
  updateEmail:     (d: object) => api.patch('/api/v1/config/email', d),
  updatePipeline:  (d: object) => api.patch('/api/v1/config/pipeline', d),
  testLlm:         (d: object = {}) => api.post('/api/v1/config/test/llm', d),
  testTelegram:    (d: object) => api.post('/api/v1/config/test/telegram', d),
}

function StatusDot({ ok }: { ok?: boolean }) {
  if (ok === undefined) return <div className="w-2 h-2 rounded-full bg-slate-600 animate-pulse" />
  return ok
    ? <div className="w-2 h-2 rounded-full bg-teal-400 shadow-[0_0_6px_rgba(45,212,191,0.8)]" />
    : <div className="w-2 h-2 rounded-full bg-rose-400" />
}

function SecretInput({ label, value, onChange, placeholder }: {
  label: string; value: string; onChange: (v: string) => void; placeholder?: string
}) {
  const [show, setShow] = useState(false)
  return (
    <div className="space-y-1">
      <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">{label}</p>
      <div className="relative">
        <input
          type={show ? 'text' : 'password'}
          className="input pr-9"
          value={value}
          onChange={e => onChange(e.target.value)}
          placeholder={placeholder}
        />
        <button
          type="button"
          onClick={() => setShow(s => !s)}
          className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300"
        >
          {show ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
        </button>
      </div>
    </div>
  )
}

function Section({ title, icon: Icon, color, children, defaultOpen = true }: {
  title: string; icon: any; color: string; children: any; defaultOpen?: boolean
}) {
  const [open, setOpen] = useState<boolean>(defaultOpen)
  return (
    <div className="card overflow-hidden">
      <button
        onClick={() => setOpen(prev => !prev)}
        className="w-full flex items-center gap-3 p-4 hover:bg-slate-800/30 transition-colors text-left"
      >
        <div className={`w-8 h-8 rounded-lg flex items-center justify-center ${color}`}>
          <Icon className="w-4 h-4" />
        </div>
        <span className="font-medium text-slate-200 flex-1">{title}</span>
        {open ? <ChevronUp className="w-4 h-4 text-slate-500" /> : <ChevronDown className="w-4 h-4 text-slate-500" />}
      </button>
      {open && (
        <div className="px-4 pb-4 space-y-4 border-t border-slate-800/60 pt-4">
          {children}
        </div>
      )}
    </div>
  )
}

const LLM_MODELS = [
  // ── Cloud (API key required) ────────────────────────────────────────────
  { label: 'OpenAI GPT-4o Mini (recommended)', value: 'openai/gpt-4o-mini' },
  { label: 'OpenAI GPT-4o',                    value: 'openai/gpt-4o' },
  { label: 'OpenAI GPT-3.5 Turbo',             value: 'openai/gpt-3.5-turbo' },
  { label: 'Groq Llama 3.1 70B (free tier)',   value: 'groq/llama-3.1-70b-versatile' },
  { label: 'Groq Llama 3.1 8B (fastest free)', value: 'groq/llama-3.1-8b-instant' },
  { label: 'Google Gemini 1.5 Flash',           value: 'gemini/gemini-1.5-flash' },
  { label: 'Google Gemini 1.5 Pro',             value: 'gemini/gemini-1.5-pro' },
  { label: 'Anthropic Claude Sonnet',           value: 'anthropic/claude-sonnet-4-6' },
  { label: 'DeepSeek Chat',                     value: 'deepseek/deepseek-chat' },
  // ── Local via Ollama (no API key, free) ────────────────────────────────
  { label: 'Ollama Qwen 2.5 14B  (8GB RAM)',    value: 'ollama/qwen2.5:14b' },
  { label: 'Ollama Qwen 2.5 7B   (5GB RAM)',    value: 'ollama/qwen2.5:7b' },
  { label: 'Ollama Qwen 2.5 3B   (3GB RAM)',    value: 'ollama/qwen2.5:3b' },
  { label: 'Ollama Qwen 1.5 1.8B (2GB RAM) ←low spec', value: 'ollama/qwen:1.8b' },
  { label: 'Ollama Llama 3.2 3B  (3GB RAM)',    value: 'ollama/llama3.2:3b' },
  { label: 'Ollama Llama 3.2 1B  (1.5GB RAM) ←low spec', value: 'ollama/llama3.2:1b' },
  { label: 'Ollama Mistral 7B    (5GB RAM)',    value: 'ollama/mistral:7b' },
  { label: 'Ollama Phi-3 Mini    (2GB RAM) ←low spec',   value: 'ollama/phi3:mini' },
]

const SERVICES = ['postgres', 'redis', 'qdrant', 'llm', 'telegram', 'scheduler']

export default function SettingsPage() {
  const { data: cfg, refetch: refetchCfg } = useQuery({
    queryKey: ['config'],
    queryFn:  () => configApi.get().then(r => r.data),
  })
  const { data: status, refetch: refetchStatus } = useQuery({
    queryKey: ['config-status'],
    queryFn:  () => configApi.status().then(r => r.data),
    refetchInterval: 30000,
  })

  const [llmModel,     setLlmModel]     = useState('openai/gpt-4o-mini')
  const [openaiKey,    setOpenaiKey]    = useState('')
  const [geminiKey,    setGeminiKey]    = useState('')
  const [groqKey,      setGroqKey]      = useState('')
  const [anthropicKey, setAnthropicKey] = useState('')
  const [deepseekKey,  setDeepseekKey]  = useState('')

  const [botToken,    setBotToken]    = useState('')
  const [webhookUrl,  setWebhookUrl]  = useState('')
  const [chatId,      setChatId]      = useState('')

  const [baseUrl, setBaseUrl] = useState('http://localhost:3000')

  const [smtpHost, setSmtpHost] = useState('smtp.gmail.com')
  const [smtpPort, setSmtpPort] = useState('587')
  const [smtpUser, setSmtpUser] = useState('')
  const [smtpPass, setSmtpPass] = useState('')

  const [discHours,   setDiscHours]   = useState('6')
  const [scoreMins,   setScoreMins]   = useState('60')
  const [threshold,   setThreshold]   = useState('75')
  const [dailyLimit,  setDailyLimit]  = useState('5')
  const [location,    setLocation]    = useState('Bangalore')
  const [keywords,    setKeywords]    = useState('')
  const [autoEnabled, setAutoEnabled] = useState(false)

  // Pipeline step toggles
  const [doResume,   setDoResume]   = useState(true)
  const [doCover,    setDoCover]    = useState(true)
  const [doOutreach, setDoOutreach] = useState(false)
  const [doEmail,    setDoEmail]    = useState(true)

  useEffect(() => {
    if (!cfg) return
    setLlmModel(cfg.llm?.model || 'openai/gpt-4o-mini')
    setWebhookUrl(cfg.telegram?.webhook_url || '')
    setChatId(cfg.telegram?.chat_id || '')
    setBaseUrl(cfg.app?.base_url || 'http://localhost:3000')
    setSmtpHost(cfg.email?.smtp_host || 'smtp.gmail.com')
    setSmtpPort(String(cfg.email?.smtp_port || 587))
    setSmtpUser(cfg.email?.smtp_user || '')
    setDiscHours(String(cfg.scheduler?.discovery_hours || 6))
    setScoreMins(String(cfg.scheduler?.score_minutes || 60))
    setThreshold(String(cfg.automode?.threshold || cfg.scheduler?.min_score_notify || 75))
    setDailyLimit(String(cfg.automode?.limit || cfg.scheduler?.daily_limit || 5))
    setLocation(cfg.automode?.location || cfg.scheduler?.location || 'Bangalore')
    const kw = cfg.automode?.keywords
    setKeywords(Array.isArray(kw) ? kw.join(', ') : (cfg.scheduler?.keywords || ''))
    setAutoEnabled(cfg.automode?.enabled || false)
    if (cfg.pipeline) {
      setDoResume(cfg.pipeline.customise_resume   !== false)
      setDoCover(cfg.pipeline.cover_letter        !== false)
      setDoOutreach(cfg.pipeline.recruiter_outreach === true)
      setDoEmail(cfg.pipeline.draft_email         !== false)
    }
  }, [cfg])

  const saveLlm = useMutation({
    mutationFn: () => configApi.updateLlm({
      model: llmModel,
      ...(openaiKey    ? { openai_key:    openaiKey }    : {}),
      ...(geminiKey    ? { gemini_key:    geminiKey }    : {}),
      ...(groqKey      ? { groq_key:      groqKey }      : {}),
      ...(anthropicKey ? { anthropic_key: anthropicKey } : {}),
      ...(deepseekKey  ? { deepseek_key:  deepseekKey }  : {}),
    }),
    onSuccess: () => { toast.success('LLM settings saved'); refetchCfg() },
    onError:   () => toast.error('Failed to save LLM settings'),
  })

  const testLlm = useMutation({
    mutationFn: () => configApi.testLlm({
      model: llmModel,
      ...(openaiKey    ? { openai_key:    openaiKey }    : {}),
      ...(geminiKey    ? { gemini_key:    geminiKey }    : {}),
      ...(groqKey      ? { groq_key:      groqKey }      : {}),
      ...(anthropicKey ? { anthropic_key: anthropicKey } : {}),
      ...(deepseekKey  ? { deepseek_key:  deepseekKey }  : {}),
    }),
    onSuccess: (r: any) => {
      if (r.data.ok) toast.success(`LLM OK: ${String(r.data.response || '').slice(0, 50)}`)
      else toast.error(`LLM Error: ${String(r.data.error || '').slice(0, 80)}`)
    },
  })

  const saveTelegram = useMutation({
    mutationFn: () => configApi.updateTelegram({
      ...(botToken   ? { bot_token:   botToken }   : {}),
      ...(webhookUrl ? { webhook_url: webhookUrl } : {}),
      ...(chatId     ? { chat_id:     chatId }     : {}),
    }),
    onSuccess: () => { toast.success('Telegram settings saved'); refetchCfg(); refetchStatus() },
    onError:   () => toast.error('Failed to save Telegram settings'),
  })

  const testTelegram = useMutation({
    mutationFn: () => configApi.testTelegram({ chat_id: chatId }),
    onSuccess: (r: any) => {
      if (r.data.ok) toast.success('Test message sent!')
      else toast.error(`Error: ${String(r.data.error || '').slice(0, 80)}`)
    },
  })

  const saveApp = useMutation({
    mutationFn: () => configApi.updateApp({ base_url: baseUrl }),
    onSuccess: () => { toast.success('App settings saved'); refetchCfg() },
  })

  const savePipeline = useMutation({
    mutationFn: () => configApi.updatePipeline({
      customise_resume:   doResume,
      cover_letter:       doCover,
      recruiter_outreach: doOutreach,
      draft_email:        doEmail,
    }),
    onSuccess: () => toast.success('Pipeline settings saved'),
  })

  const saveEmail = useMutation({
    mutationFn: () => configApi.updateEmail({
      smtp_host: smtpHost,
      smtp_port: parseInt(smtpPort, 10),
      smtp_user: smtpUser,
      ...(smtpPass ? { smtp_pass: smtpPass } : {}),
    }),
    onSuccess: () => toast.success('Email settings saved'),
  })

  const saveScheduler = useMutation({
    mutationFn: () => configApi.updateScheduler({
      discovery_hours: parseInt(discHours, 10),
      score_minutes:   parseInt(scoreMins, 10),
      threshold:       parseInt(threshold, 10),
      daily_limit:     parseInt(dailyLimit, 10),
      location,
      keywords: keywords.split(',').map((k: string) => k.trim()).filter(Boolean),
      enabled: autoEnabled,
    }),
    onSuccess: () => { toast.success('Scheduler settings saved'); refetchCfg() },
  })

  return (
    <div className="p-3 sm:p-6 space-y-4 max-w-3xl">
      <div>
        <h1 className="display text-xl sm:text-2xl text-slate-100">Settings</h1>
        <p className="mono text-xs text-slate-500 mt-1">Configure your AI Job Copilot instance</p>
      </div>

      {/* Service Status */}
      <Section title="Service Status" icon={Zap} color="bg-teal-500/20 text-teal-400">
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
          {SERVICES.map((svc: string) => {
            const s = status?.[svc]
            return (
              <div key={svc} className="flex items-center gap-2 p-2.5 rounded-lg bg-slate-800/60">
                <StatusDot ok={s?.ok} />
                <div className="min-w-0">
                  <p className="text-xs font-medium text-slate-300 capitalize truncate">{s?.label || svc}</p>
                  {s?.model    && <p className="mono text-[10px] text-slate-600 truncate">{s.model}</p>}
                  {s?.username && <p className="mono text-[10px] text-slate-600 truncate">@{s.username}</p>}
                  {!s?.ok && s?.error && <p className="mono text-[10px] text-rose-500 truncate">{s.error}</p>}
                </div>
              </div>
            )
          })}
        </div>
        <button onClick={() => refetchStatus()} className="btn-ghost text-xs">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh status
        </button>
      </Section>

      {/* LLM Provider */}
      <Section title="LLM Provider" icon={Bot} color="bg-violet-500/20 text-violet-400">
        <div className="space-y-1">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Model</p>
          <select className="input" value={llmModel} onChange={e => setLlmModel(e.target.value)}>
            {LLM_MODELS.map((m: { label: string; value: string }) => (
              <option key={m.value} value={m.value}>{m.label}</option>
            ))}
          </select>
          <p className="mono text-[10px] text-slate-600">
            Current: <span className="text-teal-500">{cfg?.llm?.model}</span>
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <SecretInput label="OpenAI API Key"    value={openaiKey}    onChange={setOpenaiKey}    placeholder={cfg?.llm?.openai_key    || 'sk-...'} />
          <SecretInput label="Groq API Key"      value={groqKey}      onChange={setGroqKey}      placeholder={cfg?.llm?.groq_key      || 'gsk_...'} />
          <SecretInput label="Gemini API Key"    value={geminiKey}    onChange={setGeminiKey}    placeholder={cfg?.llm?.gemini_key    || 'AIza...'} />
          <SecretInput label="Anthropic API Key" value={anthropicKey} onChange={setAnthropicKey} placeholder={cfg?.llm?.anthropic_key || 'sk-ant-...'} />
          <SecretInput label="DeepSeek API Key"  value={deepseekKey}  onChange={setDeepseekKey}  placeholder={cfg?.llm?.deepseek_key  || 'sk-...'} />
        </div>

        <div className="flex gap-2 flex-wrap">
          <button onClick={() => saveLlm.mutate()} disabled={saveLlm.isPending} className="btn-primary text-xs">
            {saveLlm.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Save LLM Settings
          </button>
          <button onClick={() => testLlm.mutate()} disabled={testLlm.isPending} className="btn-ghost text-xs">
            <TestTube className="w-3.5 h-3.5" />
            {testLlm.isPending ? 'Testing...' : 'Test Connection'}
          </button>
        </div>

        <div className="bg-slate-800/40 rounded-lg p-3 space-y-1">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-wider mb-1">Free options</p>
          <p className="text-xs text-slate-400">1. <a href="https://console.groq.com" target="_blank" rel="noreferrer" className="text-teal-400 hover:underline">groq.com</a> — Free, fast. Select Groq Llama 3.1 70B</p>
          <p className="text-xs text-slate-400">2. <a href="https://platform.openai.com" target="_blank" rel="noreferrer" className="text-teal-400 hover:underline">OpenAI</a> — Best quality. GPT-4o-mini ~$0.001/resume</p>
          <p className="text-xs text-slate-400">3. Ollama — Local, free. Install Ollama then pull qwen2.5:14b</p>
        </div>
      </Section>

      {/* Telegram */}
      <Section title="Telegram Bot" icon={Send} color="bg-blue-500/20 text-blue-400">
        <SecretInput
          label="Bot Token (from @BotFather)"
          value={botToken}
          onChange={setBotToken}
          placeholder={cfg?.telegram?.bot_token || '1234567890:AAB...'}
        />

        <div className="space-y-1">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Your Chat ID</p>
          <input
            className="input"
            value={chatId}
            onChange={e => setChatId(e.target.value)}
            placeholder="8935116632 — send /chatid to your bot"
          />
        </div>

        <div className="space-y-1">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Public Webhook URL</p>
          <input
            className="input"
            value={webhookUrl}
            onChange={e => setWebhookUrl(e.target.value)}
            placeholder="https://your-tunnel.trycloudflare.com"
          />
          <p className="mono text-[10px] text-slate-600">
            Run: <span className="text-teal-500">cloudflared tunnel --url http://localhost:8000</span>
          </p>
        </div>

        <div className="flex gap-2 flex-wrap">
          <button onClick={() => saveTelegram.mutate()} disabled={saveTelegram.isPending} className="btn-primary text-xs">
            {saveTelegram.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Save & Register Webhook
          </button>
          <button
            onClick={() => testTelegram.mutate()}
            disabled={testTelegram.isPending || !chatId}
            className="btn-ghost text-xs"
          >
            <TestTube className="w-3.5 h-3.5" />
            {testTelegram.isPending ? 'Sending...' : 'Send Test Message'}
          </button>
        </div>
      </Section>

      {/* Scheduler & Automode */}
      <Section title="Scheduler & Automode" icon={Clock} color="bg-amber-500/20 text-amber-400">
        <div className="flex items-center justify-between p-3 rounded-lg bg-slate-800/50">
          <div>
            <p className="text-sm font-medium text-slate-200">Automode</p>
            <p className="text-xs text-slate-500 mt-0.5">Auto-discover, score, and draft applications</p>
          </div>
          <button
            onClick={() => setAutoEnabled(prev => !prev)}
            className={`relative w-11 h-6 rounded-full transition-colors ${autoEnabled ? 'bg-teal-500' : 'bg-slate-700'}`}
          >
            <span className={`absolute top-1 w-4 h-4 rounded-full bg-white transition-transform shadow ${autoEnabled ? 'translate-x-6' : 'translate-x-1'}`} />
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1">
            <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Discovery every (hours)</p>
            <input type="number" className="input" value={discHours} onChange={e => setDiscHours(e.target.value)} min={1} max={24} />
          </div>
          <div className="space-y-1">
            <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Score every (minutes)</p>
            <input type="number" className="input" value={scoreMins} onChange={e => setScoreMins(e.target.value)} min={5} max={120} />
          </div>
          <div className="space-y-1">
            <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Min match score to draft (%)</p>
            <input type="number" className="input" value={threshold} onChange={e => setThreshold(e.target.value)} min={30} max={100} />
          </div>
          <div className="space-y-1">
            <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Max applications per day</p>
            <input type="number" className="input" value={dailyLimit} onChange={e => setDailyLimit(e.target.value)} min={1} max={20} />
          </div>
        </div>

        <div className="space-y-1">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Discovery location</p>
          <input className="input" value={location} onChange={e => setLocation(e.target.value)} placeholder="Bangalore, Hyderabad, Mumbai..." />
        </div>

        <div className="space-y-1">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Search keywords (comma separated)</p>
          <input className="input" value={keywords} onChange={e => setKeywords(e.target.value)} placeholder="Java, Spring Boot, Kafka, Kubernetes" />
          <p className="mono text-[10px] text-slate-600">Leave empty to auto-derive from your profile skills</p>
        </div>

        <button onClick={() => saveScheduler.mutate()} disabled={saveScheduler.isPending} className="btn-primary text-xs">
          {saveScheduler.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          Save Scheduler Settings
        </button>
      </Section>

      {/* Pipeline Steps */}
      <Section title="Application Pipeline Steps" icon={Zap} color="bg-emerald-500/20 text-emerald-400" defaultOpen={false}>
        <p className="text-xs text-slate-400">
          Choose which steps run automatically when a job application is drafted.
          Disabling a step skips that agent — useful if you prefer to write your own cover letter or already have a standard resume.
        </p>

        <div className="space-y-3">
          {[
            { key: 'resume',   label: 'Customise Resume (Agent 7)',     desc: 'Rewrites your resume with keywords from the job description. Disable to use your original resume as-is.', val: doResume,   set: setDoResume,   recommended: true },
            { key: 'cover',    label: 'Generate Cover Letter (Agent 8)', desc: 'Creates a tailored 3-paragraph cover letter for each role. Disable if you prefer to write your own.', val: doCover,    set: setDoCover,    recommended: true },
            { key: 'email',    label: 'Draft Application Email (Agent 10)', desc: 'Assembles the complete email with subject, body, and attachments. Disable only if you plan to send manually.', val: doEmail,    set: setDoEmail,    recommended: true },
            { key: 'outreach', label: 'Recruiter Outreach Message (Agent 9)', desc: 'Drafts a LinkedIn/email outreach message to the recruiter. Enable for proactive outreach beyond the job application.', val: doOutreach, set: setDoOutreach, recommended: false },
          ].map((item: any) => (
            <div key={item.key} className="flex items-start gap-3 p-3 rounded-lg bg-slate-800/50">
              <button
                onClick={() => item.set((prev: boolean) => !prev)}
                className={`relative mt-0.5 w-11 h-6 rounded-full transition-colors flex-shrink-0 ${item.val ? 'bg-teal-500' : 'bg-slate-700'}`}
              >
                <span className={`absolute top-1 w-4 h-4 rounded-full bg-white transition-transform shadow ${item.val ? 'translate-x-6' : 'translate-x-1'}`} />
              </button>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <p className="text-sm font-medium text-slate-200">{item.label}</p>
                  {item.recommended && <span className="badge-teal text-[10px]">recommended</span>}
                  {!item.recommended && <span className="badge-slate text-[10px]">optional</span>}
                </div>
                <p className="text-xs text-slate-500 mt-0.5">{item.desc}</p>
              </div>
            </div>
          ))}
        </div>

        <button onClick={() => savePipeline.mutate()} disabled={savePipeline.isPending} className="btn-primary text-xs">
          {savePipeline.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          Save Pipeline Settings
        </button>
      </Section>

      {/* App URL */}
      <Section title="App Configuration" icon={Globe} color="bg-slate-500/20 text-slate-400" defaultOpen={false}>
        <div className="space-y-1">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Public Base URL</p>
          <input className="input" value={baseUrl} onChange={e => setBaseUrl(e.target.value)} placeholder="http://localhost:3000" />
          <p className="mono text-[10px] text-slate-600">Set to your Cloudflare URL for mobile access and Telegram links.</p>
        </div>
        <button onClick={() => saveApp.mutate()} disabled={saveApp.isPending} className="btn-primary text-xs">
          {saveApp.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          Save App Settings
        </button>
      </Section>

      {/* Email / SMTP */}
      <Section title="Email / SMTP" icon={Mail} color="bg-rose-500/20 text-rose-400" defaultOpen={false}>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1">
            <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">SMTP Host</p>
            <input className="input" value={smtpHost} onChange={e => setSmtpHost(e.target.value)} placeholder="smtp.gmail.com" />
          </div>
          <div className="space-y-1">
            <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">SMTP Port</p>
            <input type="number" className="input" value={smtpPort} onChange={e => setSmtpPort(e.target.value)} placeholder="587" />
          </div>
          <div className="space-y-1">
            <p className="mono text-[10px] text-slate-500 uppercase tracking-wider">Email Address</p>
            <input type="email" className="input" value={smtpUser} onChange={e => setSmtpUser(e.target.value)} placeholder="you@gmail.com" />
          </div>
          <SecretInput label="App Password" value={smtpPass} onChange={setSmtpPass} placeholder={cfg?.email?.smtp_pass || 'Gmail App Password'} />
        </div>
        <div className="bg-slate-800/40 rounded-lg p-3">
          <p className="mono text-[10px] text-slate-500 uppercase tracking-wider mb-1">Gmail setup</p>
          <p className="text-xs text-slate-400">Enable 2FA → Google Account → Security → App Passwords → Generate for "Mail"</p>
        </div>
        <button onClick={() => saveEmail.mutate()} disabled={saveEmail.isPending} className="btn-primary text-xs">
          {saveEmail.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          Save Email Settings
        </button>
      </Section>
    </div>
  )
}