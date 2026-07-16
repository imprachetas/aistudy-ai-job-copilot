import axios from 'axios'

/**
 * The browser must always call relative URLs (e.g. /api/v1/...).
 * Vite dev server proxies /api → http://api:8000 (Docker container name).
 * This way the browser never needs to resolve "api" — only the Vite proxy does.
 * Setting baseURL to '' means all calls go to the same origin (localhost:3000),
 * and the Vite proxy forwards them to the FastAPI container.
 */
const api = axios.create({
  baseURL: '',       // empty = same origin → Vite proxy handles /api/* forwarding
  timeout: 120000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('access_token')
      localStorage.removeItem('user')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

// ── Auth ──────────────────────────────────────────────────────────────────────
export const authApi = {
  login: (email: string, password: string) =>
    api.post('/api/v1/auth/login', { email, password }),
  register: (email: string, password: string, fullName?: string, gdprConsent = true) =>
    api.post('/api/v1/auth/register', {
      email, password,
      full_name: fullName,
      gdpr_consent: true,
    }),
  me: () => api.get('/api/v1/auth/me'),
  logout: () => api.post('/api/v1/auth/logout'),
}

// ── Ingestion (Agents 1 & 2) ──────────────────────────────────────────────────
export const ingestionApi = {
  uploadResume: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return api.post('/api/v1/ingestion/resume/upload', fd)
  },
  scrapeLinkedIn: (url: string) =>
    api.post('/api/v1/ingestion/linkedin/url', { linkedin_url: url }),
  resumeVersions: () => api.get('/api/v1/ingestion/resume/versions'),
}

// ── Profile (Agent 3) ─────────────────────────────────────────────────────────
export const profileApi = {
  get:         () => api.get('/api/v1/profile/'),
  build:       () => api.post('/api/v1/profile/build'),
  update:      (data: object) => api.patch('/api/v1/profile/', data),
  skillsGraph: () => api.get('/api/v1/profile/skills-graph'),
}

// ── Jobs (Agents 4–6) ─────────────────────────────────────────────────────────
export const jobsApi = {
  discover:   (body: object) => api.post('/api/v1/jobs/discover', body),
  list:       (params?: object) => api.get('/api/v1/jobs/', { params }),
  get:        (id: string) => api.get(`/api/v1/jobs/${id}`),
  score:      (id: string) => api.post(`/api/v1/jobs/${id}/score`),
  scoreBatch: () => api.post('/api/v1/jobs/score-batch'),
  rank:       () => api.post('/api/v1/jobs/rank'),
  similar:    (id: string, topK = 5) =>
    api.get(`/api/v1/jobs/${id}/similar`, { params: { top_k: topK } }),
}

// ── Applications (Agents 7–11) ────────────────────────────────────────────────
export const appApi = {
  customiseResume: (jobId: string) =>
    api.post(`/api/v1/applications/${jobId}/resume/customise`),
  generateCoverLetter: (body: object) =>
    api.post('/api/v1/applications/cover-letter/generate', body),
  regenerateCoverLetter: (id: string, body: object) =>
    api.post(`/api/v1/applications/cover-letter/${id}/regenerate`, body),
  generateOutreach: (jobId: string, body: object) =>
    api.post(`/api/v1/applications/${jobId}/outreach`, body),
  draftEmail: (jobId: string) =>
    api.post(`/api/v1/applications/${jobId}/email/draft`),
  previewEmail: (appId: string) =>
    api.get(`/api/v1/applications/${appId}/email/preview`),
  requestApproval: (appId: string) =>
    api.post(`/api/v1/applications/${appId}/request-approval`),
  approve: (appId: string, body?: object) =>
    api.post(`/api/v1/applications/${appId}/approve`, body ?? {}),
  reject: (appId: string, body: object) =>
    api.post(`/api/v1/applications/${appId}/reject`, body),
  pendingApprovals: () => api.get('/api/v1/applications/pending-approval'),
}

// ── Pipeline (Agents 12–16) ───────────────────────────────────────────────────
export const pipelineApi = {
  submit:         (appId: string) => api.post(`/api/v1/pipeline/submit/${appId}`),
  interviewPrep:  (appId: string) => api.get(`/api/v1/pipeline/interview-prep/${appId}`),
  refreshInterview:(appId: string) => api.post(`/api/v1/pipeline/interview-prep/${appId}/refresh`),
  salaryInfo:     (appId: string) => api.get(`/api/v1/pipeline/salary/${appId}`),
  tracker:        () => api.get('/api/v1/pipeline/tracker'),
  updateStatus:   (appId: string, body: object) =>
    api.patch(`/api/v1/pipeline/tracker/${appId}/status`, body),
  followUps:      () => api.get('/api/v1/pipeline/tracker/follow-ups'),
  analytics:      (days?: number) =>
    api.get('/api/v1/pipeline/analytics', { params: { days } }),
  submitFeedback: (body: object) => api.post('/api/v1/pipeline/feedback', body),
  learningSummary:() => api.get('/api/v1/pipeline/feedback/summary'),
  resetLearning:  () => api.delete('/api/v1/pipeline/feedback/reset'),
}

// ── Telegram ──────────────────────────────────────────────────────────────────
export const telegramApi = {
  info:       () => api.get('/api/v1/telegram/info'),
  setup:      (webhookUrl: string) =>
    api.post('/api/v1/telegram/setup', { webhook_url: webhookUrl }),
  deleteSetup:() => api.delete('/api/v1/telegram/setup'),
  test:       (chatId: string, message?: string) =>
    api.post('/api/v1/telegram/test', { chat_id: chatId, message }),
  notifyTest: (chatId: string) =>
    api.post('/api/v1/telegram/notify-test', { chat_id: chatId }),
}

// ── Notifications ─────────────────────────────────────────────────────────────
export const notificationsApi = {
  updatePrefs: (channels: string[]) =>
    api.patch('/api/v1/notifications/preferences', { channels }),
  gdprExport:  () => api.get('/api/v1/gdpr/export'),
  gdprDelete:  () => api.delete('/api/v1/gdpr/delete'),
}

export default api