# AI Job Copilot

> Autonomous AI-powered job search and application platform.
> Local-first · Human-in-the-loop · 16 specialised agents · Telegram integration

---
<img width="950" height="431" alt="image" src="https://github.com/user-attachments/assets/d810e163-c9cb-4f59-9e24-e618cd540954" />


## What it does

AI Job Copilot continuously discovers jobs across LinkedIn, Naukri, Indeed, Wellfound, and more — scores every job against your profile, customises your resume and cover letter, drafts the application email, and **waits for your approval before sending anything**. After submission it tracks the full lifecycle, preps you for interviews, and learns from your feedback to improve over time.

```
Resume uploaded
  → Agent 1 parses it
  → Agent 2 scrapes LinkedIn
  → Agent 3 builds canonical profile
  → Agent 4 discovers jobs continuously
  → Agent 5 scores every job (0–100)
  → Agent 6 ranks by match + recency
  → Agent 7 customises resume for each role
  → Agent 8 writes cover letter
  → Agent 9 drafts recruiter outreach
  → Agent 10 assembles application email
  → Agent 11 notifies you (web + email + Telegram + WhatsApp)
  → YOU approve or reject
  → Agent 12 submits (only after approval)
  → Agent 13 generates interview prep pack
  → Agent 14 provides salary negotiation scripts
  → Agent 15 tracks full FSM lifecycle
  → Agent 16 learns from your feedback
```

---

## Quick start

### Prerequisites
- Docker + Docker Compose
- Node.js 20+ (for local frontend dev)
- Python 3.12+ (for local backend dev)

### 1. Clone and configure

```bash
git clone <repo>
cd ai-job-copilot
cp .env.example .env
# Edit .env — minimum required fields:
#   DATABASE_URL, JWT_SECRET, ENCRYPTION_KEY
#   LLM_MODEL (default: ollama/qwen2.5:14b — runs fully local)
```

### 2. Generate encryption key

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# Paste output into .env as ENCRYPTION_KEY
```

### 3. Start everything

```bash
docker compose up
```

| Service   | URL                        |
|-----------|----------------------------|
| Frontend  | http://localhost:3000       |
| API docs  | http://localhost:8000/docs  |
| Qdrant UI | http://localhost:6333/dashboard |
| Neo4j UI  | http://localhost:7474       |

### 4. First run

1. Open http://localhost:3000 → Register
2. Go to **My Profile** → upload your resume (PDF or DOCX)
3. Click **Rebuild profile** to merge and embed
4. Go to **Job Discovery** → click **Discover**
5. Jobs appear ranked by match score within minutes

---

## LLM configuration

Swap any LLM provider by changing one line in `.env`. Zero code changes.

```env
# Local (default — no API key needed)
LLM_MODEL=ollama/qwen2.5:14b

# OpenAI
LLM_MODEL=openai/gpt-4o
OPENAI_API_KEY=sk-...

# Google Gemini
LLM_MODEL=gemini/gemini-1.5-pro
GEMINI_API_KEY=...

# Anthropic Claude
LLM_MODEL=anthropic/claude-sonnet-4-6
ANTHROPIC_API_KEY=...

# DeepSeek (cheap + capable)
LLM_MODEL=deepseek/deepseek-chat
DEEPSEEK_API_KEY=...

# Groq (fastest inference)
LLM_MODEL=groq/llama-3.1-70b
GROQ_API_KEY=...

# MiniMax M3
LLM_MODEL=minimax/abab6.5-chat
MINIMAX_API_KEY=...
```

Per-agent overrides (optional):
```env
LLM_MODEL_RESUME=openai/gpt-4o        # Agent 1 — use stronger model for parsing
LLM_MODEL_COVER_LETTER=openai/gpt-4o  # Agent 8 — stronger writing
LLM_MODEL_MATCHING=groq/llama-3.1-70b # Agent 5 — use fast model for scoring
LLM_MODEL_INTERVIEW=openai/gpt-4o     # Agent 13 — deep research
```

---

## Telegram integration

1. Message `@BotFather` on Telegram → `/newbot` → copy the token
2. Add to `.env`: `TELEGRAM_BOT_TOKEN=your-token`
3. Restart: `docker compose restart api`
4. For local dev, expose with ngrok: `ngrok http 8000`
5. Open **Settings** page in the web app → paste ngrok URL → click **Register**
6. Message your bot `/start` to get your chat ID
7. Send test message from Settings page

**Bot commands:**
```
/start          Register and link account
/jobs           Top 5 matched jobs today
/pending        Applications awaiting approval
/status         Pipeline summary
/approve <id>   Approve an application
/reject <id>    Reject with reason
/help           All commands
```

Inline approve/reject buttons are sent automatically when a new application draft is ready.

---

## Notification channels

| Channel   | Trigger event                        | Config needed              |
|-----------|--------------------------------------|----------------------------|
| Web UI    | All events (real-time WebSocket)     | None                       |
| Email     | Approval requests, submissions       | SMTP_USER + SMTP_PASS      |
| Telegram  | All events + inline action buttons   | TELEGRAM_BOT_TOKEN         |
| WhatsApp  | Approval requests                    | WHATSAPP_TOKEN + PHONE_ID  |

---

## Job scoring model

| Dimension         | Weight | Scoring method                              |
|-------------------|--------|---------------------------------------------|
| Skills match      | 30%    | Qdrant cosine similarity + keyword overlap  |
| Experience years  | 20%    | Required vs actual, capped at 1.0           |
| Domain expertise  | 15%    | Semantic domain classification (BFSI etc.)  |
| Seniority         | 10%    | Level distance penalty                       |
| AI/Agentic exp    | 10%    | LangGraph, RAG, Ollama keyword detection     |
| Salary fit        | 8%     | Expected vs posted range                    |
| Location/remote   | 5%     | Preference match                            |
| Architecture exp  | 2%     | System design signals in JD                 |

Jobs below `MATCH_SCORE_THRESHOLD` (default: 60) are auto-archived.
Jobs above `MATCH_SCORE_AUTO_NOTIFY` (default: 80) trigger immediate notification.

---

## Human-in-the-loop guarantee

**Applications are NEVER submitted without explicit user approval.**

```
draft_ready → pending_approval → [USER APPROVES] → submitted
                              → [USER REJECTS]  → archived
```

Approval channels: web UI button, email reply, Telegram inline button.
48-hour timeout: auto-archived if no decision is made.

---

## Project structure

```
ai-job-copilot/
├── .env.example                    # All environment variables documented
├── docker-compose.yml              # Full local stack (6 services)
│
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py                 # FastAPI app, startup, routes
│       ├── core/
│       │   ├── config.py           # Settings (pydantic-settings + .env)
│       │   ├── database.py         # Async SQLAlchemy + PostgreSQL
│       │   ├── llm.py              # LiteLLM universal router
│       │   ├── redis_client.py     # Redis streams, queues, pub/sub
│       │   └── security.py         # JWT, RBAC, password hashing
│       ├── models/
│       │   └── user.py             # All 10 SQLAlchemy models + enums
│       ├── schemas/
│       │   └── auth.py             # All Pydantic request/response schemas
│       ├── agents/                 # 16 agent implementations
│       │   ├── resume_intelligence.py      # Agent 1
│       │   ├── linkedin_intelligence.py    # Agent 2
│       │   ├── core_agents.py              # Agents 3, 4, 5, 6
│       │   ├── application_materials.py    # Agents 7, 8, 9, 10, 11
│       │   └── application_agents.py       # Agents 12, 13, 14, 15, 16
│       ├── adapters/
│       │   └── base.py             # Job scrapers: LinkedIn, Naukri, Indeed, Wellfound, Glassdoor
│       ├── api/v1/routes/
│       │   ├── auth.py             # Login, register, me
│       │   ├── ingestion.py        # Agents 1 & 2 endpoints
│       │   ├── profile.py          # Agent 3 endpoints
│       │   ├── jobs.py             # Agents 4, 5, 6 endpoints
│       │   ├── applications.py     # Agents 7–11 endpoints
│       │   ├── pipeline.py         # Agents 12–16 endpoints
│       │   ├── notifications.py    # WebSocket + GDPR
│       │   └── telegram.py         # Bot webhook + setup + test
│       └── services/
│           ├── telegram.py         # Bot logic, commands, notifications
│           ├── notifications.py    # Unified dispatcher (all channels)
│           ├── qdrant_service.py   # Vector embeddings + similarity
│           ├── neo4j_service.py    # Skills graph
│           ├── job_service.py      # Job query helpers
│           ├── tracking_service.py # Kanban, analytics, follow-ups
│           ├── encryption.py       # Fernet resume encryption
│           └── audit.py            # GDPR audit log
│
└── frontend/
    ├── Dockerfile                  # Production (nginx, multi-stage)
    ├── Dockerfile.dev              # Development (vite dev server)
    ├── nginx.conf                  # SPA routing fix (try_files)
    ├── index.html
    ├── package.json
    ├── tailwind.config.js
    ├── vite.config.ts
    └── src/
        ├── App.tsx                 # Router with auth guard
        ├── main.tsx
        ├── index.css               # Dark command-center theme
        ├── lib/api.ts              # Axios client + all API calls
        ├── store/index.ts          # Zustand (auth + UI state)
        ├── components/layout/
        │   ├── Sidebar.tsx         # Collapsible nav with live pulse
        │   └── AppLayout.tsx       # Shell with toast provider
        └── pages/
            ├── Login.tsx           # Auth page
            ├── Dashboard.tsx       # Command center + radar widget
            ├── Jobs.tsx            # Split-panel job browser
            ├── Profile.tsx         # Resume upload + skills editor
            ├── Approvals.tsx       # Review + approve/reject
            ├── Applications.tsx    # Full application table
            ├── Tracker.tsx         # Kanban FSM board
            ├── Interview.tsx       # Agent 13 prep pack
            ├── Learning.tsx        # Agent 16 weight visualiser
            └── Settings.tsx        # Telegram + notification setup
```

---

## Stack

| Component       | Technology                              |
|-----------------|-----------------------------------------|
| Backend         | Python FastAPI (async)                  |
| Frontend        | React 18 + Tailwind CSS                 |
| Agent framework | LangGraph (workflow orchestration)      |
| LLM router      | LiteLLM (swap any provider via .env)    |
| Vector DB       | Qdrant (~50 MB RAM)                     |
| Relational DB   | PostgreSQL (~100 MB RAM)               |
| Graph DB        | Neo4j (~200 MB RAM)                     |
| Event queue     | Redis Streams + pub/sub (~30 MB RAM)   |
| Web automation  | Playwright (job scrapers + submission)  |
| Notifications   | Email (SMTP) + Telegram + WhatsApp      |
| Secrets         | python-dotenv + SOPS encryption         |
| Containers      | Docker Compose (dev) → K8s (Phase 5)   |

---

## Environment variables reference

See `.env.example` for the full list with comments.

Minimum to get started:
```env
DATABASE_URL=postgresql://copilot:copilot_dev@postgres:5432/jobcopilot
JWT_SECRET=<random-64-char-string>
ENCRYPTION_KEY=<fernet-key>
LLM_MODEL=ollama/qwen2.5:14b
```

---

## API documentation

Full Swagger UI available at http://localhost:8000/docs when running.

40+ endpoints across 8 route groups:
- `/api/v1/auth/*`          — Authentication
- `/api/v1/ingestion/*`     — Resume + LinkedIn parsing
- `/api/v1/profile/*`       — Profile management
- `/api/v1/jobs/*`          — Discovery, scoring, ranking
- `/api/v1/applications/*`  — Materials + approval
- `/api/v1/pipeline/*`      — Submission, tracking, learning
- `/api/v1/notifications/*` — WebSocket, GDPR
- `/api/v1/telegram/*`      — Bot setup and webhook

---

## Development

### Backend only

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
cp ../.env.example ../.env   # fill in values
uvicorn app.main:app --reload --port 8000
```

### Frontend only

```bash
cd frontend
npm install
npm run dev   # → http://localhost:3000
```

### Full stack

```bash
docker compose up
```

---

## Version

v1.0.0 — Initial complete release
=======
# ai-job-copilot
AI-powered job search assistant that automates job discovery, resume matching, application tracking, and interview preparation using autonomous agents.
