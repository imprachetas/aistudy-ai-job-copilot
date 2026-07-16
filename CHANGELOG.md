# AI Job Copilot — Changelog & Status

---

## v1.0.0 — 2026-06-03 (Current release)

### ✅ COMPLETED — Infrastructure

| File | Description |
|------|-------------|
| `docker-compose.yml` | Full 6-service local stack: FastAPI, PostgreSQL, Redis, Qdrant, Neo4j, Ollama |
| `backend/Dockerfile` | Python 3.12 + Playwright Chromium |
| `frontend/Dockerfile` | Multi-stage: Node build → nginx serve |
| `frontend/Dockerfile.dev` | Vite dev server with hot reload |
| `frontend/nginx.conf` | SPA routing fix (`try_files`) + API proxy |
| `.env.example` | All 30+ env vars documented with examples |

### ✅ COMPLETED — Backend core

| File | Description |
|------|-------------|
| `app/main.py` | FastAPI app factory, lifespan, CORS, health/ready probes |
| `app/core/config.py` | Pydantic-settings: all providers, LiteLLM model strings, Telegram, WhatsApp |
| `app/core/database.py` | Async SQLAlchemy engine, session factory, `init_db()` |
| `app/core/llm.py` | LiteLLM universal router — `complete()`, per-agent model override, all 7 providers |
| `app/core/redis_client.py` | Full Redis event contract: streams, approval queue, pub/sub, cache |
| `app/core/security.py` | JWT create/decode, bcrypt hashing, `CurrentUser` + `AdminUser` FastAPI deps |

### ✅ COMPLETED — Database models

| File | Description |
|------|-------------|
| `app/models/user.py` | 10 tables: users, profiles, resumes, jobs, job_scores, applications, cover_letters, outreach_msgs, feedback, audit_logs |
| `app/schemas/auth.py` | All Pydantic v2 request/response schemas (30+ schemas) |

### ✅ COMPLETED — All 16 agents

| Agent | File | Status |
|-------|------|--------|
| 1 — Resume Intelligence | `agents/resume_intelligence.py` | ✅ Full: PDF/DOCX parse, LLM extract, SHA-256 dedup, Qdrant embed |
| 2 — LinkedIn Intelligence | `agents/linkedin_intelligence.py` | ✅ Full: Playwright scrape + manual export fallback |
| 3 — Profile Builder | `agents/core_agents.py` | ✅ Full: merge, dedup, Neo4j graph, Qdrant re-embed |
| 4 — Job Discovery | `agents/core_agents.py` | ✅ Full: adapter dispatch, dedup, Redis stream publish |
| 5 — Job Matching | `agents/core_agents.py` | ✅ Full: 8-factor scoring, cosine similarity, LLM why-match |
| 6 — Job Ranking | `agents/core_agents.py` | ✅ Full: weighted rank with recency decay |
| 7 — Resume Customisation | `agents/application_materials.py` | ✅ Full: JD keyword inject, factual accuracy enforced, encrypted |
| 8 — Cover Letter | `agents/application_materials.py` | ✅ Full: 3-para structure, tone detection, regenerate with feedback |
| 9 — Recruiter Outreach | `agents/application_materials.py` | ✅ Full: LinkedIn/email, 3 subject variants |
| 10 — Email Drafting | `agents/application_materials.py` | ✅ Full: full package assembly, draft-only |
| 11 — Approval Gate | `agents/application_materials.py` | ✅ Full: Redis 48h timeout, multi-channel notify, approve/reject |
| 12 — Application Submission | `agents/application_agents.py` | ✅ Full: email send via SMTP, Playwright stub, confirmation logged |
| 13 — Interview Preparation | `agents/application_agents.py` | ✅ Full: 20 questions, system design, salary benchmarks, mock plan |
| 14 — Salary Negotiation | `agents/application_agents.py` | ✅ Full: market benchmarks, counter-offer script, BATNA |
| 15 — Application Tracking | `agents/application_agents.py` | ✅ Full: FSM status update, follow-up, auto interview prep trigger |
| 16 — Learning & Feedback | `agents/application_agents.py` | ✅ Full: feedback capture, rank score adjustment, reset |

### ✅ COMPLETED — Job source adapters

| File | Sources |
|------|---------|
| `adapters/base.py` | LinkedIn (Playwright + mock fallback), Naukri (Playwright + mock), Indeed (Playwright), Wellfound (Playwright), Glassdoor (stub — bot detection), adapter registry |

### ✅ COMPLETED — Services

| File | Description |
|------|-------------|
| `services/telegram.py` | Full bot: 7 commands, 6 notification templates, inline approve/reject buttons, webhook handler |
| `services/notifications.py` | Unified dispatcher → web + email + Telegram + WhatsApp from one call |
| `services/qdrant_service.py` | Profile + job embedding, cosine similarity, collection bootstrap, similar job search |
| `services/neo4j_service.py` | Skills graph upsert, career path query, skills-to-company graph |
| `services/job_service.py` | Ranked job list with filters, job+score join query |
| `services/tracking_service.py` | Kanban grouping, analytics summary, overdue follow-ups |
| `services/encryption.py` | Fernet symmetric encryption for resume at rest |
| `services/audit.py` | GDPR audit log helper |

### ✅ COMPLETED — API routes (40+ endpoints)

| File | Routes |
|------|--------|
| `routes/auth.py` | POST /register, POST /login, GET /me, POST /logout |
| `routes/ingestion.py` | POST /resume/upload, GET /resume/versions, GET /resume/{id}/download, POST /linkedin/url, POST /linkedin/manual |
| `routes/profile.py` | GET /, POST /build, PATCH /, GET /skills-graph |
| `routes/jobs.py` | POST /discover, GET /, GET /{id}, POST /{id}/score, POST /score-batch, POST /rank, GET /{id}/similar |
| `routes/applications.py` | POST /{job_id}/resume/customise, POST /cover-letter/generate, POST /cover-letter/{id}/regenerate, POST /{job_id}/outreach, POST /{job_id}/email/draft, GET /{id}/email/preview, POST /{id}/request-approval, POST /{id}/approve, POST /{id}/reject, GET /pending-approval |
| `routes/pipeline.py` | POST /submit/{id}, GET /interview-prep/{id}, POST /interview-prep/{id}/refresh, GET /salary/{id}, GET /tracker, PATCH /tracker/{id}/status, GET /tracker/follow-ups, GET /analytics, POST /feedback, GET /feedback/summary, DELETE /feedback/reset |
| `routes/notifications.py` | PATCH /notifications/preferences, WS /ws/notifications/{uid}, GET /gdpr/export, DELETE /gdpr/delete |
| `routes/telegram.py` | POST /webhook, GET /info, POST /setup, DELETE /setup, POST /test, POST /notify-test |

### ✅ COMPLETED — Frontend (10 pages)

| File | Description |
|------|-------------|
| `pages/Login.tsx` | Auth page — sign in / register with GDPR consent |
| `pages/Dashboard.tsx` | Command center — live radar, stat cards, top jobs, pending approvals |
| `pages/Jobs.tsx` | Split-panel job browser — score rings, score breakdown bars, missing skills |
| `pages/Profile.tsx` | Drag-drop resume upload, LinkedIn URL, skill chips, experience timeline, preferences |
| `pages/Approvals.tsx` | Review panel — email preview, approve with edits, reject with reason |
| `pages/Applications.tsx` | Full table of all applications with status badges |
| `pages/Tracker.tsx` | Kanban board — 7 status columns, hover status updates, analytics |
| `pages/Interview.tsx` | Agent 13 output — collapsible questions, system design, salary benchmarks |
| `pages/Learning.tsx` | Agent 16 — weight bars with trend arrows, tone preference, quick feedback |
| `pages/Settings.tsx` | 4-step Telegram setup, channel toggles, bot command reference |

---

## ⏳ PENDING — Phase 2 (weeks 13–24)

### High priority

| Item | Description | Effort |
|------|-------------|--------|
| `LangGraph workflows` | Wire all agents into proper LangGraph state machines with checkpointing | Large |
| `Alembic migrations` | Database migration scripts instead of `create_all` (production-ready) | Medium |
| `Background workers` | Celery or ARQ worker for async agent execution (currently inline) | Large |
| `LinkedIn auth session` | Persistent authenticated Playwright session for scraping without block | Large |
| `Playwright Naukri` | Full Naukri form-fill for job submission | Medium |
| `Playwright LinkedIn Easy Apply` | LinkedIn Easy Apply via Playwright | Large |
| `WhatsApp approval buttons` | Interactive WhatsApp Business API approval buttons (currently text only) | Medium |
| `Email approval reply parsing` | Parse email replies to capture approve/reject decisions | Medium |

### Medium priority

| Item | Description | Effort |
|------|-------------|--------|
| `Resume PDF export` | Generate a downloadable formatted PDF from customised resume | Medium |
| `Cover letter PDF export` | Formatted PDF cover letter download | Small |
| `Salary benchmark web search` | Live Glassdoor/Levels.fyi scraping for real salary data | Medium |
| `Company news enrichment` | Auto-fetch recent company news for interview prep and cover letters | Medium |
| `Approval timeout cron` | Auto-archive applications when 48h Redis TTL expires | Small |
| `Follow-up email generator` | Agent to draft follow-up emails 7 days after submission | Small |
| `Dashboard analytics charts` | Recharts line/bar charts in Dashboard + Tracker | Small |
| `Skills gap analysis page` | Dedicated page showing profile vs market skill gaps | Medium |
| `Job search filters persistence` | Save user's filter preferences across sessions | Small |

### Low priority / Phase 3 (weeks 25–40)

| Item | Description | Effort |
|------|-------------|--------|
| `Kubernetes manifests` | K8s deployment YAML for all services + HPA | Large |
| `Helm chart` | Helm chart for one-command K8s deploy | Medium |
| `Browser extension` | One-click job capture from any job board | Large |
| `Voice interview practice` | Speech-to-text mock interviews with LLM feedback | Large |
| `GitHub activity enrichment` | Auto-surface relevant GitHub projects per job | Medium |
| `Referral network agent` | Find 2nd-degree LinkedIn connections at target companies | Large |
| `Market intelligence` | Hiring velocity, layoff risk, salary trend signals | Large |
| `LLM fine-tuning` | Fine-tune local model on user's approved materials | Very Large |
| `Multi-user / team mode` | Support multiple users with shared company blocklist | Large |
| `ATS bypass optimisation` | Analyse ATS systems and optimise resume formatting | Medium |
| `Glassdoor review enrichment` | Pull Glassdoor culture/interview reviews into company research | Medium |

---

## 🐛 Known issues / limitations

| Issue | Workaround | Fix planned |
|-------|-----------|-------------|
| LinkedIn scraping blocked in production | Use manual JSON export via Settings page | LinkedIn official API (requires approval) |
| Glassdoor adapter returns empty | Bot detection too strong | Glassdoor API or third-party provider |
| LangGraph not yet wired | Agents run sequentially inline | Phase 2 background workers |
| `score_all_pending` runs synchronously | Small job sets only | Background worker queue |
| Interview questions capped at 20 | LLM token limit | Paginated generation |
| Salary benchmarks are estimated | Based on posted range ± adjustment | Web search integration |
| WhatsApp only sends text | Buttons require Business API approval | WhatsApp Business API |
| Neo4j optional (graceful skip) | Skills graph won't populate | Make startup non-blocking ✅ already done |

---

## Versioning convention

- `v1.x.x` — Minor changes (single file fixes, small features)
- `v2.0.0` — Major changes (new agents, new integrations, architecture changes)

**Change delivery:**
- Minor change → single file shared
- Major change → new zip with CHANGELOG entry

---

## Files changed this session (v1.0.0)

**New files added:**
- `backend/app/agents/resume_intelligence.py`
- `backend/app/agents/linkedin_intelligence.py`
- `backend/app/agents/core_agents.py` (agents 3–6)
- `backend/app/agents/application_materials.py` (agents 7–11)
- `backend/app/agents/application_agents.py` (agents 12–16)
- `backend/app/adapters/base.py`
- `backend/app/services/telegram.py`
- `backend/app/services/notifications.py`
- `backend/app/services/qdrant_service.py`
- `backend/app/services/neo4j_service.py`
- `backend/app/services/job_service.py`
- `backend/app/services/tracking_service.py`
- `backend/app/services/encryption.py`
- `backend/app/api/v1/routes/telegram.py`
- `frontend/src/pages/Settings.tsx`
- `README.md`
- `CHANGELOG.md`

**Modified files:**
- `backend/app/core/config.py` — added Telegram + WhatsApp fields
- `backend/app/api/v1/__init__.py` — added Telegram router
- `frontend/src/App.tsx` — added Settings route, fixed router structure
- `frontend/src/components/layout/Sidebar.tsx` — added Settings nav item
- `frontend/vite.config.ts` — added `host: true`, preview config
- `frontend/nginx.conf` — SPA routing fix
- `.env.example` — added Telegram, WhatsApp, APP_BASE_URL
