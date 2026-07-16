"""AI Job Copilot — FastAPI application entry point."""

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.database import init_db
from app.core.redis_client import close_redis, get_redis

settings = get_settings()


# ── Logging ───────────────────────────────────────────────────────────────────
# Must be configured before any logger.info() calls.

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)

# Suppress verbose third-party loggers
for _noisy in ("httpx", "httpcore", "openai", "litellm", "apscheduler", "watchfiles"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


# ── OpenAPI tag metadata ───────────────────────────────────────────────────────

TAGS_METADATA = [
    {
        "name": "auth",
        "description": """
**Authentication** — JWT-based auth. All endpoints (except `/auth/*`) require
`Authorization: Bearer <token>` header.

- `POST /auth/register` — create account with email + password
- `POST /auth/login` → returns `access_token` (24h expiry)
- `GET  /auth/me`    → current user info
        """,
    },
    {
        "name": "Agent 1: Resume Intelligence",
        "description": """
**Agent 1** parses uploaded resumes using GPT-4o-mini.

**Internal steps:**
1. Receive PDF/DOCX via multipart upload
2. Extract text with `pypdf2` / `python-docx`
3. LLM prompt: extract skills with confidence, years of experience, seniority level, domains
4. Embed resume text → 384-dim vector → store in **Qdrant** (`profiles` collection)
5. Save `Resume` record to **PostgreSQL** (content encrypted with Fernet)
6. Trigger Agent 3 (Profile Builder) to merge

**LLM call:** `LiteLLM → gpt-4o-mini` · ~500 tokens · fallback: regex skill extractor
        """,
    },
    {
        "name": "Agent 2: LinkedIn Intelligence",
        "description": """
**Agent 2** scrapes a LinkedIn profile URL using **Playwright** with stealth mode.

**Internal steps:**
1. Launch headless Chromium with anti-bot headers (User-Agent, sec-ch-ua, timezone=Asia/Kolkata)
2. Navigate to profile URL, wait for DOM
3. Extract: positions (title, company, duration), skills, education, certifications
4. Normalise durations → years of experience per role
5. Return structured JSON → merged with resume data by Agent 3

**No LLM call** — pure DOM scraping. Falls back to manual data if Playwright fails.
        """,
    },
    {
        "name": "Agent 3: Profile Builder",
        "description": """
**Agent 3** merges resume + LinkedIn data into a unified profile.

**Internal steps:**
1. Read latest `Resume` record (decrypted) + LinkedIn data
2. Deduplicate skills (same skill from both sources → keep higher confidence)
3. Sort skills by `confidence × years` score
4. Classify seniority: junior / mid / senior / lead / principal (based on years + titles)
5. Store `Profile` record in **PostgreSQL**
6. Update **Neo4j** graph: `(User)-[HAS_SKILL]->(Skill)-[REQUIRED_BY]->(JobRole)`
7. Re-embed profile → **Qdrant** for semantic job matching

**Called automatically** after resume upload or LinkedIn scrape.
        """,
    },
    {
        "name": "Agent 4: Job Discovery",
        "description": """
**Agent 4** scrapes jobs from multiple sources using Playwright adapters.

**Internal steps per adapter:**
1. Build source-specific URL (Naukri: `/java-jobs-in-bangalore`, LinkedIn: `/jobs/search/`)
2. Launch stealth Playwright browser (anti-bot: no `webdriver` property, fake plugins)
3. Wait for job cards to load, scroll to trigger lazy loading
4. Parse cards: title, company, location, salary, tech stack, source URL
5. Compute `content_hash` = md5(title + company + location) for deduplication
6. Save new jobs to **PostgreSQL** `jobs` table (skip duplicates)
7. Publish job IDs to **Redis** stream `jobs:stream` for scoring pipeline

**Fallback:** If Playwright fails (bot detection / network), returns curated mock jobs.

**Sources:** NaukriAdapter · LinkedInAdapter · IndeedAdapter · WellfoundAdapter · GlassdoorAdapter
        """,
    },
    {
        "name": "Agent 5: Job Matching",
        "description": """
**Agent 5** scores each job against the user's profile using an 8-factor weighted model.

**Scoring formula:**
```
match_score = Σ(factor_score × weight) × 100

Weights:
  skills        30%  — keyword overlap between JD and profile skills
  experience    20%  — years required vs years in profile
  domain        15%  — BFSI / Fintech / AI domain alignment
  seniority     10%  — Senior / Lead / Principal match
  ai_exp        10%  — LangGraph, RAG, LLM, Agentic AI keywords
  salary         8%  — posted range vs profile expectation
  location       5%  — city match or remote flag
  architecture   2%  — Microservices, K8s, distributed systems
```

**LLM call** (per job): generates `why_match` explanation + `missing_skills` + `upskilling_suggestions`

**Semantic match**: cosine similarity between job embedding and profile embedding (Qdrant)

**Output**: `JobScore` record in PostgreSQL + publish to `jobs:scored` Redis stream
        """,
    },
    {
        "name": "Agent 6: Job Ranking",
        "description": """
**Agent 6** ranks scored jobs using a recency-weighted formula.

**Formula:**
```
rank_score = match_score × recency_factor

recency_factor:
  posted < 24h  → 1.00  (no penalty)
  posted < 3d   → 0.95
  posted < 7d   → 0.90
  posted < 14d  → 0.80
  older         → 0.70
```

Updates `rank_position` and `rank_score` on all `JobScore` records for the user.
No LLM call — pure math.
        """,
    },
    {
        "name": "agents-7-10: application materials",
        "description": """
**Agents 7 → 10** run the application pipeline for a single job.

**Agent 7 — Resume Customisation:**
- Read original resume (decrypted from PostgreSQL)
- LLM prompt: rewrite resume injecting JD keywords, reorder sections by relevance
- Save as new `Resume` version (original never modified)
- Record `keyword_changes` diff

**Agent 8 — Cover Letter:**
- LLM prompt: 3-paragraph cover letter (hook → value prop → CTA)
- Tone sourced from user Learning config: formal / professional / casual / energetic / concise
- Detects company culture from JD (startup vs enterprise → adjusts tone)

**Agent 9 — Recruiter Outreach (optional):**
- LLM prompt: LinkedIn / email outreach message (≤ 300 words)
- 3 subject-line variants generated

**Agent 10 — Email Draft:**
- Assembles: subject + body + cover letter + resume reference
- Status set to `draft_ready`
- Never sends — human approval required (Agent 11)

Each step is **individually toggleable** via `PATCH /api/v1/config/pipeline`.
        """,
    },
    {
        "name": "agents-11-12: approval & submission",
        "description": """
**Agent 11 — Approval Gate** (mandatory human-in-the-loop):
1. Set application status → `pending_approval`
2. Set `approval_notified_at` timestamp (48h window starts)
3. Store Redis key `approval:{id}` with 172 800 s TTL
4. POST to Telegram Bot API: `sendMessage` with inline keyboard
   - ✅ Approve & Submit → `callback_data: approve:{id}`
   - ❌ Reject            → `callback_data: reject:{id}`
5. Scheduler checks every 30 min → auto-archives if 48h exceeded

**Agent 12 — Application Submission** (only after Agent 11 approval):
1. Receive Telegram callback `approve:{id}`
2. Load application email draft from PostgreSQL
3. Send via **SMTP** (Gmail App Password) with resume PDF attached
4. Set status → `submitted`
5. Send Telegram confirmation notification
6. Set 7-day follow-up reminder in scheduler
        """,
    },
    {
        "name": "agents-12-16: submission, tracking & learning",
        "description": """
**Agent 13 — Interview Preparation:**
- LLM generates: company summary, 20 interview questions, system design scenarios
- Split: 40% technical · 30% behavioural · 30% system design
- Salary benchmarks from market data

**Agent 14 — Salary Negotiation:**
- Calculates P25 / P50 / P75 from posted range ± market data
- Recommended ask = P50 × 1.15
- LLM generates word-for-word negotiation script + BATNA

**Agent 15 — Application Tracking:**
- Finite state machine:
  `discovered → scored → draft_ready → pending_approval
   → approved → submitted → screening → interview_scheduled
   → offer_received → accepted / rejected / archived`
- Kanban board view in web UI
- `/status` Telegram command shows pipeline summary

**Agent 16 — Learning & Feedback:**
- Adjusts scoring weights based on approve / reject patterns
- Suppresses sources with high rejection rate
- Learns tone preferences from approved cover letters
- Manual overrides: weight sliders, keyword filters, salary minimum
- Config stored in `user.preferences.learning` (PostgreSQL JSONB)
        """,
    },
    {
        "name": "scheduler",
        "description": """
**APScheduler** runs 5 background jobs autonomously.

| Job                 | Interval      | What it does                                                        |
|---------------------|---------------|---------------------------------------------------------------------|
| `job_discovery`     | Every 6h      | Run Agent 4 for all active users (profile-derived keywords)         |
| `job_scoring`       | Every 60 min  | Run Agents 5+6, then trigger automode if enabled                    |
| `approval_timeout`  | Every 30 min  | Archive 48h-expired approvals, send 6h warnings                     |
| `followup_reminders`| Every 2h      | Send follow-up nudges for submitted applications                    |
| `daily_stats`       | 8 am daily    | Send Telegram summary: jobs found, apps sent, response rate         |

**Automode** (Sprint 1C): when enabled, `job_scoring` chains into the full LangGraph
pipeline automatically — draft → notify → wait for Telegram approval.

**LangGraph pipeline** (Sprint 1A): `POST /pipeline/run` triggers the 6-node StateGraph:
```
discover_jobs → score_jobs → rank_jobs → filter_threshold → process_application → build_summary
```
Each node checkpointed with MemorySaver. Conditional edge after `filter_threshold`.
        """,
    },
    {
        "name": "configuration",
        "description": """
**Runtime configuration** — all settings changeable via API without restart.

Settings stored in two places:
- `os.environ`              — affects running process immediately (LLM keys, model name)
- `user.preferences` (JSONB) — per-user settings (automode, learning config)

API keys are **masked** in GET responses (last 4 chars visible).
`PATCH /config/llm`      injects keys into `os.environ` → LiteLLM picks them up immediately.
`PATCH /config/pipeline` toggles individual agent steps (stored in `os.environ`).
        """,
    },
    {
        "name": "telegram",
        "description": """
**Telegram Bot** (@prasant_job_agent_bot) — webhook-based.

**Webhook flow:**
```
Phone → Telegram servers
      → POST https://{cloudflare_url}/api/v1/telegram/webhook
      → handle_update()
      → handlers dict
      → _cmd_* function
```

**Callback flow (inline buttons):**
```
Tap ✅ Approve → callback_query.data = "approve:{uuid}"
              → approve_application(uuid)
              → Agent 12 submits
```

**Automode commands:**  `/automode on|off|status`, `/config threshold|limit|location|keywords`
**Discovery commands:** `/scan`, `/jobs`
**Approval commands:**  `/pending`, `/approve {id}`, `/reject {id}`
**System commands:**    `/schedule`, `/status`, `/chatid`, `/link`, `/help`
        """,
    },
    {
        "name": "health",
        "description": "Health and readiness checks for Docker / Kubernetes liveness probes.",
    },
]


# ── Lifespan (startup / shutdown) ─────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ───────────────────────────────────────────────────────────────
    print(f"[startup] {settings.APP_NAME} v{settings.APP_VERSION}")
    print(f"[startup] LLM: {settings.LLM_MODEL}")

    await init_db()
    print("[startup] PostgreSQL tables ready")

    try:
        r = await get_redis()
        await r.ping()
        print("[startup] Redis connected")
    except Exception as e:
        print(f"[startup] Redis warning: {e}")

    try:
        from app.services.qdrant_service import ensure_collections
        await ensure_collections()
        print("[startup] Qdrant collections ready")
    except Exception as e:
        print(f"[startup] Qdrant warning (non-fatal): {e}")

    try:
        from app.services.neo4j_service import get_driver
        driver = get_driver()
        async with driver.session() as session:
            await session.run("RETURN 1")
        print("[startup] Neo4j connected")
    except Exception as e:
        print(f"[startup] Neo4j warning (non-fatal): {e}")

    try:
        from app.core.scheduler import start_scheduler
        await start_scheduler()
        print(
            f"[startup] Scheduler started — "
            f"discovery every {settings.SCHEDULER_DISCOVERY_HOURS}h, "
            f"scoring every {settings.SCHEDULER_SCORE_MINUTES}m"
        )
    except Exception as e:
        print(f"[startup] Scheduler warning (non-fatal): {e}")

    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    try:
        from app.core.scheduler import stop_scheduler
        await stop_scheduler()
    except Exception:
        pass

    await close_redis()

    try:
        from app.services.neo4j_service import close_driver
        await close_driver()
    except Exception:
        pass

    print("[shutdown] All services stopped")


# ── Custom ReDoc HTML ─────────────────────────────────────────────────────────

_REDOC_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Job Copilot — API Reference</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#0f172a;color:#e2e8f0;min-height:100vh}
.header{background:#1e293b;border-bottom:1px solid #334155;padding:16px 24px;position:sticky;top:0;z-index:100;display:flex;align-items:center;gap:12px}
.logo{width:32px;height:32px;background:#0d9488;border-radius:8px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:14px;color:#fff;flex-shrink:0}
.header h1{font-size:16px;font-weight:600;color:#f1f5f9}
.header .ver{font-size:11px;background:#1d4ed8;color:#bfdbfe;padding:2px 8px;border-radius:20px;font-family:monospace}
.layout{display:flex;height:calc(100vh - 57px)}
.sidebar{width:260px;background:#1e293b;border-right:1px solid #334155;overflow-y:auto;flex-shrink:0;padding:12px 0}
.sidebar h3{font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:.08em;padding:8px 16px 4px;font-family:monospace}
.nav-item{display:flex;align-items:center;gap:8px;padding:7px 16px;cursor:pointer;font-size:13px;color:#94a3b8;border-left:2px solid transparent;transition:all .15s}
.nav-item:hover{color:#e2e8f0;background:#0f172a}
.nav-item.active{color:#2dd4bf;border-left-color:#2dd4bf;background:#0f172a}
.method-badge{font-size:9px;font-family:monospace;font-weight:700;padding:1px 5px;border-radius:3px;flex-shrink:0}
.m-get{background:#166534;color:#86efac}.m-post{background:#1e3a5f;color:#93c5fd}
.m-patch{background:#78350f;color:#fcd34d}.m-delete{background:#7f1d1d;color:#fca5a5}
.content{flex:1;overflow-y:auto;padding:24px}
.endpoint-card{background:#1e293b;border:1px solid #334155;border-radius:10px;margin-bottom:16px;overflow:hidden}
.ep-header{padding:14px 18px;cursor:pointer;display:flex;align-items:flex-start;gap:12px}
.ep-header:hover{background:#243047}
.ep-path{font-family:monospace;font-size:13px;color:#e2e8f0;font-weight:500}
.ep-summary{font-size:12px;color:#64748b;margin-top:3px}
.ep-body{padding:0 18px 16px;border-top:1px solid #334155;display:none}
.ep-body.open{display:block}
.chevron{margin-left:auto;color:#64748b;font-size:16px;transition:transform .2s;flex-shrink:0;line-height:1;user-select:none}
.ep-header.open .chevron{transform:rotate(180deg);color:#2dd4bf}
.section-label{font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:.06em;font-family:monospace;margin:14px 0 6px}
pre{background:#0f172a;border:1px solid #334155;border-radius:6px;padding:12px;font-size:12px;font-family:monospace;overflow-x:auto;color:#a5f3fc;line-height:1.6}
.tags-header{font-size:18px;font-weight:600;color:#f1f5f9;margin-bottom:4px;padding-bottom:10px;border-bottom:1px solid #334155}
.tag-desc{font-size:13px;color:#94a3b8;line-height:1.7;margin-bottom:16px;white-space:pre-wrap}
.loading{display:flex;align-items:center;justify-content:center;height:100%;color:#64748b;font-size:14px}
.agent-chip{font-size:10px;padding:2px 8px;background:#312e81;color:#c4b5fd;border-radius:20px;font-family:monospace;flex-shrink:0}
.try-btn{margin-top:10px;padding:6px 14px;background:#0d9488;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer;font-family:monospace}
.try-btn:hover{background:#0f766e}
.param-row{display:flex;align-items:center;gap:8px;padding:4px 0;font-size:12px}
.param-name{font-family:monospace;color:#a5f3fc;min-width:120px}
.param-in{font-size:10px;padding:1px 5px;background:#1e3a5f;color:#93c5fd;border-radius:3px;font-family:monospace}
.param-req{font-size:10px;padding:1px 5px;background:#7f1d1d;color:#fca5a5;border-radius:3px}
.param-opt{font-size:10px;padding:1px 5px;background:#14532d;color:#86efac;border-radius:3px}
::-webkit-scrollbar{width:5px;height:5px}
::-webkit-scrollbar-track{background:#1e293b}
::-webkit-scrollbar-thumb{background:#334155;border-radius:3px}
</style>
</head>
<body>
<div class="header">
  <div class="logo">AI</div>
  <h1>AI Job Copilot</h1>
  <span class="ver">v1.0.0</span>
  <span style="margin-left:auto;font-size:12px;color:#475569">
    <a href="/docs" style="color:#2dd4bf;text-decoration:none">Swagger UI →</a>
  </span>
</div>
<div class="layout">
  <div class="sidebar" id="sidebar"><div class="loading">Loading...</div></div>
  <div class="content"  id="content"><div class="loading">Fetching OpenAPI spec...</div></div>
</div>

<script>
let spec = null;
let activeTag = null;

const METHOD_COLORS = {
  get: 'm-get', post: 'm-post', patch: 'm-patch',
  put: 'm-patch', delete: 'm-delete'
};

async function loadSpec() {
  try {
    const ctrl = new AbortController();
    const tid  = setTimeout(() => ctrl.abort(), 8000);
    const r    = await fetch('/openapi.json', { signal: ctrl.signal });
    clearTimeout(tid);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    spec = await r.json();
    renderSidebar();
    if (spec.tags && spec.tags.length > 0) {
      showTag(spec.tags[0].name);
    } else {
      showAllEndpoints();
    }
  } catch (e) {
    const msg = e.name === 'AbortError'
      ? 'Timeout — API may still be starting up. <a href="javascript:loadSpec()" style="color:#2dd4bf">Retry</a>'
      : 'Error: ' + e.message + ' — <a href="/docs" style="color:#2dd4bf">Try Swagger UI instead</a>';
    document.getElementById('sidebar').innerHTML =
      '<div class="loading" style="padding:16px;font-size:12px">Error</div>';
    document.getElementById('content').innerHTML =
      '<div style="padding:24px;color:#94a3b8;font-size:13px">' + msg + '</div>';
  }
}

function showAllEndpoints() {
  let html = '<div class="tags-header">All Endpoints</div>';
  Object.entries(spec.paths || {}).forEach(([path, methods]) => {
    Object.entries(methods).forEach(([method, op]) => {
      html += renderEndpoint(method, path, op);
    });
  });
  document.getElementById('content').innerHTML = html;
}

function renderSidebar() {
  if (!spec.tags) {
    document.getElementById('sidebar').innerHTML = '<div class="loading">No tags</div>';
    return;
  }
  document.getElementById('sidebar').innerHTML = spec.tags.map(tag =>
    `<div class="nav-item" onclick="showTag('${tag.name}')" id="nav-${encodeURIComponent(tag.name)}">
       <span style="font-size:11px">${tag.name}</span>
     </div>`
  ).join('');
}

function showTag(tagName) {
  activeTag = tagName;
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  const navEl = document.getElementById('nav-' + encodeURIComponent(tagName));
  if (navEl) navEl.classList.add('active');

  const tagInfo = (spec.tags || []).find(t => t.name === tagName);
  let html = '<div class="tags-header">' + tagName + '</div>';
  if (tagInfo && tagInfo.description) {
    html += '<div class="tag-desc">' + escapeHtml(tagInfo.description).trim() + '</div>';
  }

  let count = 0;
  Object.entries(spec.paths || {}).forEach(([path, methods]) => {
    Object.entries(methods).forEach(([method, op]) => {
      if (!op.tags || !op.tags.includes(tagName)) return;
      count++;
      html += renderEndpoint(method, path, op);
    });
  });

  if (count === 0) {
    html += '<div style="color:#475569;font-size:13px;padding:16px 0">No endpoints in this group yet.</div>';
  }
  document.getElementById('content').innerHTML = html;
}

function renderEndpoint(method, path, op) {
  const id     = 'ep-' + Math.random().toString(36).slice(2);
  const mClass = METHOD_COLORS[method] || 'm-get';

  let html = `
    <div class="endpoint-card">
      <div class="ep-header" id="hdr-${id}" onclick="toggleEp('${id}')">
        <span class="method-badge ${mClass}">${method.toUpperCase()}</span>
        <div style="flex:1">
          <div class="ep-path">${escapeHtml(path)}</div>
          ${op.summary ? `<div class="ep-summary">${escapeHtml(op.summary)}</div>` : ''}
        </div>
        ${op.tags && op.tags[0] ? `<span class="agent-chip">${escapeHtml(op.tags[0])}</span>` : ''}
        <span class="chevron">&#8964;</span>
      </div>
      <div class="ep-body" id="${id}">`;

  if (op.description) {
    html += `<div class="section-label">Description</div>
             <div style="font-size:12px;color:#94a3b8;line-height:1.7;padding:8px 0;white-space:pre-wrap">${escapeHtml(op.description.trim())}</div>`;
  }

  if (op.parameters && op.parameters.length > 0) {
    html += '<div class="section-label">Parameters</div>';
    op.parameters.forEach(p => {
      html += `<div class="param-row">
        <span class="param-name">${p.name}</span>
        <span class="param-in">${p.in}</span>
        ${p.required ? '<span class="param-req">required</span>' : '<span class="param-opt">optional</span>'}
        ${p.schema && p.schema.type ? `<span style="font-size:11px;color:#64748b">${p.schema.type}</span>` : ''}
        ${p.description ? `<span style="font-size:11px;color:#64748b"> — ${escapeHtml(p.description)}</span>` : ''}
      </div>`;
    });
  }

  if (op.requestBody) {
    html += '<div class="section-label">Request body</div>';
    const schema = Object.values(op.requestBody.content || {})[0];
    html += schema && schema.example
      ? `<pre>${escapeHtml(JSON.stringify(schema.example, null, 2))}</pre>`
      : '<div style="font-size:12px;color:#64748b;padding:4px 0">See Swagger /docs to try this endpoint</div>';
  }

  const resp200 = (op.responses || {})['200'] || (op.responses || {})['201'];
  if (resp200) {
    html += '<div class="section-label">Response 200</div>';
    const content = ((resp200.content || {})['application/json']);
    html += content && content.example
      ? `<pre>${escapeHtml(JSON.stringify(content.example, null, 2))}</pre>`
      : `<div style="font-size:12px;color:#64748b;padding:4px 0">${escapeHtml(resp200.description || '')}</div>`;
  }

  html += `<a href="/docs#/${encodeURIComponent(op.tags && op.tags[0] ? op.tags[0] : '')}" target="_blank">
             <button class="try-btn">Try in Swagger UI →</button>
           </a>
      </div>
    </div>`;
  return html;
}

function toggleEp(id) {
  const body = document.getElementById(id);
  const hdr  = document.getElementById('hdr-' + id);
  body.classList.toggle('open');
  hdr.classList.toggle('open');
}

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

loadSpec();
</script>
</body>
</html>"""


# ── FastAPI app ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI Job Copilot",
    version=settings.APP_VERSION,
    description="""
## Autonomous Agentic Job Search Platform

A **16-agent** AI system that autonomously discovers jobs, scores them against your profile,
customises application materials, and routes approval through Telegram.
**Human-in-the-loop is mandatory** — the system never submits without your explicit approval.

### Architecture
| Layer             | Technology                                              |
|-------------------|---------------------------------------------------------|
| Backend           | FastAPI (async) + SQLAlchemy + Alembic                  |
| Agent orchestration | LangGraph StateGraph with MemorySaver checkpointing   |
| LLM routing       | LiteLLM → OpenAI / Groq / Gemini / Anthropic / Ollama  |
| Vector DB         | Qdrant (semantic job matching via sentence-transformers)|
| Graph DB          | Neo4j (skills knowledge graph)                          |
| Queue             | Redis Streams (job pipeline events)                     |
| Scheduler         | APScheduler (5 autonomous background jobs)              |
| Notifications     | Telegram Bot (webhook + inline keyboards)               |

### Authentication
All endpoints require `Authorization: Bearer <token>`.
Get a token: `POST /api/v1/auth/login` → copy `access_token` → paste in 🔒 **Authorize** above.

### Quick start
1. Upload your resume → Agent 1 parses it
2. `POST /api/v1/ingestion/discover`         → Agent 4 finds jobs
3. `POST /api/v1/ingestion/score`            → Agent 5 scores them
4. `POST /api/v1/pipeline/apply/{job_id}`   → Agents 7–10 draft application
5. `POST /api/v1/applications/{id}/request-approval` → Agent 11 sends Telegram notification
6. Tap ✅ **Approve** on Telegram → Agent 12 submits

### Automode (hands-free)
Set `/automode on` in Telegram. The scheduler runs the full pipeline automatically every 6 hours.
You only interact with Telegram approval notifications.
    """,
    docs_url="/docs",
    redoc_url=None,  # custom /redoc defined below
    openapi_url="/openapi.json",
    openapi_tags=TAGS_METADATA,
    lifespan=lifespan,
)


# ── Middleware ────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def add_process_time(request: Request, call_next):
    """Inject X-Process-Time-Ms header on every response."""
    start    = time.perf_counter()
    response = await call_next(request)
    ms       = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Process-Time-Ms"] = str(ms)
    return response


# ── Custom ReDoc endpoint ─────────────────────────────────────────────────────

@app.get("/redoc", include_in_schema=False)
async def redoc_html():
    """Custom API reference — fully self-contained, no CDN required."""
    return HTMLResponse(_REDOC_HTML)


# ── Health endpoints ──────────────────────────────────────────────────────────

@app.get("/health", tags=["health"], summary="Liveness probe")
async def health():
    """Returns 200 as long as the process is running."""
    return {"status": "ok", "version": settings.APP_VERSION}


@app.get("/ready", tags=["health"], summary="Readiness probe")
async def ready():
    """Checks PostgreSQL and Redis connectivity before declaring ready."""
    from app.core.database import engine
    from sqlalchemy import text

    errors: dict[str, str] = {}

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as e:
        errors["postgres"] = str(e)

    try:
        r = await get_redis()
        await r.ping()
    except Exception as e:
        errors["redis"] = str(e)

    if errors:
        return JSONResponse(
            status_code=503,
            content={"status": "not ready", "errors": errors},
        )
    return {"status": "ready", "llm_model": settings.LLM_MODEL}


# ── API routes ────────────────────────────────────────────────────────────────

app.include_router(api_router, prefix=settings.API_V1_PREFIX)