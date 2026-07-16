"""
Configuration API — Makes the entire app configurable from the Settings UI.
Settings are stored in os.environ (runtime) and user.preferences (per-user).
API keys are masked in GET responses.
"""

import logging
import os
import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import CurrentUser

logger   = logging.getLogger(__name__)
settings = get_settings()
router   = APIRouter(prefix="/config", tags=["configuration"])


def _mask(val: str | None, show: int = 4) -> str | None:
    if not val:
        return None
    if len(val) <= show + 4:
        return "***"
    return f"{'*' * (len(val) - show)}{val[-show:]}"


@router.get("/",
    summary="Get complete app configuration",
    description="""
Returns a snapshot of all runtime configuration.

**API keys are masked** — only last 4 characters shown (e.g. `***4tix`).
To update a key, use `PATCH /config/llm` with the full key.

**Config sections:**
- `app` — base URL, version
- `llm` — current model, which providers have keys configured
- `telegram` — bot configured status, webhook URL, linked chat_id
- `email` — SMTP settings
- `scheduler` — discovery intervals, automode settings
- `pipeline` — which agent steps are enabled
- `automode` — per-user threshold, daily limit, keywords
    """)
async def get_config(current_user: CurrentUser):
    s = get_settings()
    return {
        "app": {
            "name":     s.APP_NAME,
            "version":  s.APP_VERSION,
            "base_url": s.APP_BASE_URL,
        },
        "llm": {
            "model":           s.LLM_MODEL,
            "model_resume":    s.LLM_MODEL_RESUME,
            "model_matching":  s.LLM_MODEL_MATCHING,
            "model_interview": s.LLM_MODEL_INTERVIEW,
            "openai_key":      _mask(s.OPENAI_API_KEY),
            "gemini_key":      _mask(s.GEMINI_API_KEY),
            "anthropic_key":   _mask(s.ANTHROPIC_API_KEY),
            "deepseek_key":    _mask(s.DEEPSEEK_API_KEY),
            "groq_key":        _mask(s.GROQ_API_KEY),
            "cohere_key":      _mask(s.COHERE_API_KEY),
        },
        "telegram": {
            "bot_token":   _mask(s.TELEGRAM_BOT_TOKEN, 6),
            "webhook_url": s.TELEGRAM_WEBHOOK_URL,
            "configured":  bool(s.TELEGRAM_BOT_TOKEN),
            "chat_id":     (current_user.preferences or {}).get("telegram_chat_id"),
        },
        "email": {
            "smtp_host":  s.SMTP_HOST,
            "smtp_port":  s.SMTP_PORT,
            "smtp_user":  s.SMTP_USER,
            "smtp_pass":  _mask(s.SMTP_PASS),
            "configured": bool(s.SMTP_USER and s.SMTP_PASS),
        },
        "scheduler": {
            "enabled":          s.SCHEDULER_ENABLED,
            "discovery_hours":  s.SCHEDULER_DISCOVERY_HOURS,
            "score_minutes":    s.SCHEDULER_SCORE_MINUTES,
            "timeout_minutes":  s.SCHEDULER_APPROVAL_TIMEOUT_MINUTES,
            "followup_minutes": s.SCHEDULER_FOLLOWUP_MINUTES,
            "keywords":         s.SCHEDULER_DISCOVERY_KEYWORDS,
            "location":         s.SCHEDULER_DISCOVERY_LOCATION,
            "sources":          s.SCHEDULER_DISCOVERY_SOURCES,
            "min_score_notify": s.SCHEDULER_MIN_SCORE_NOTIFY,
            "auto_draft":       s.SCHEDULER_AUTO_DRAFT,
            "daily_limit":      s.SCHEDULER_DAILY_APP_LIMIT,
        },
        "pipeline": {
            "customise_resume":   os.environ.get("PIPELINE_CUSTOMISE_RESUME",   str(s.PIPELINE_CUSTOMISE_RESUME)).lower()   != "false",
            "cover_letter":       os.environ.get("PIPELINE_COVER_LETTER",       str(s.PIPELINE_COVER_LETTER)).lower()       != "false",
            "recruiter_outreach": os.environ.get("PIPELINE_RECRUITER_OUTREACH", str(s.PIPELINE_RECRUITER_OUTREACH)).lower() != "false",
            "draft_email":        os.environ.get("PIPELINE_DRAFT_EMAIL",        str(s.PIPELINE_DRAFT_EMAIL)).lower()        != "false",
        },
        "automode": (current_user.preferences or {}).get("automode", {}),
    }


@router.get("/status", summary="Check connectivity of all services")
async def get_status(current_user: CurrentUser):
    results = {}

    try:
        from app.core.database import engine
        from sqlalchemy import text
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        results["postgres"] = {"ok": True, "label": "PostgreSQL"}
    except Exception as e:
        results["postgres"] = {"ok": False, "label": "PostgreSQL", "error": str(e)[:80]}

    try:
        from app.core.redis_client import get_redis
        r = await get_redis()
        await r.ping()
        results["redis"] = {"ok": True, "label": "Redis"}
    except Exception as e:
        results["redis"] = {"ok": False, "label": "Redis", "error": str(e)[:80]}

    try:
        from app.services.qdrant_service import get_client
        get_client().get_collections()
        results["qdrant"] = {"ok": True, "label": "Qdrant"}
    except Exception as e:
        results["qdrant"] = {"ok": False, "label": "Qdrant", "error": str(e)[:80]}

    try:
        from app.core.llm import resolve_model
        results["llm"] = {"ok": True, "label": "LLM", "model": resolve_model()}
    except Exception as e:
        results["llm"] = {"ok": False, "label": "LLM", "error": str(e)[:80]}

    try:
        s = get_settings()
        if s.TELEGRAM_BOT_TOKEN:
            import httpx
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.get(f"https://api.telegram.org/bot{s.TELEGRAM_BOT_TOKEN}/getMe")
                data = r.json()
                results["telegram"] = {"ok": data.get("ok", False), "label": "Telegram",
                                        "username": data.get("result", {}).get("username")}
        else:
            results["telegram"] = {"ok": False, "label": "Telegram", "error": "Not configured"}
    except Exception as e:
        results["telegram"] = {"ok": False, "label": "Telegram", "error": str(e)[:80]}

    try:
        from app.core.scheduler import get_scheduler_status
        sched = get_scheduler_status()
        results["scheduler"] = {"ok": sched.get("running", False), "label": "Scheduler",
                                  "jobs": len(sched.get("jobs", []))}
    except Exception as e:
        results["scheduler"] = {"ok": False, "label": "Scheduler", "error": str(e)[:80]}

    results["overall"] = all(v.get("ok") for k, v in results.items() if k != "overall")
    return results


@router.patch("/llm",
    summary="Update LLM model and API keys at runtime",
    description="""
Switches the active LLM model and/or injects API keys into the running process.

**No restart required** — keys are injected into `os.environ` immediately.
LiteLLM reads `os.environ` on each call, so the next LLM request uses the new key.

**Supported models (LiteLLM format):**
- `openai/gpt-4o-mini` — requires `openai_key`
- `groq/llama-3.1-70b-versatile` — requires `groq_key` (free tier available)
- `gemini/gemini-1.5-flash` — requires `gemini_key`
- `anthropic/claude-sonnet-4-6` — requires `anthropic_key`
- `deepseek/deepseek-chat` — requires `deepseek_key`
- `ollama/qwen2.5:14b` — no key needed, Ollama must be running on localhost:11434

**Body example:**
```json
{ "model": "groq/llama-3.1-70b-versatile", "groq_key": "gsk_..." }
```
    """)
async def update_llm(body: dict, current_user: CurrentUser):
    updated = []

    if body.get("model"):
        os.environ["LLM_MODEL"] = body["model"]
        updated.append(f"model={body['model']}")

    key_map = {
        "openai_key":    "OPENAI_API_KEY",
        "gemini_key":    "GEMINI_API_KEY",
        "anthropic_key": "ANTHROPIC_API_KEY",
        "deepseek_key":  "DEEPSEEK_API_KEY",
        "groq_key":      "GROQ_API_KEY",
        "cohere_key":    "COHERE_API_KEY",
    }
    for body_key, env_key in key_map.items():
        val = (body.get(body_key) or "").strip()
        if val and not re.match(r'^\*+', val):
            os.environ[env_key] = val
            updated.append(f"{body_key}=***{val[-4:]}")

    try:
        from app.core.llm import _inject_api_keys
        _inject_api_keys()
    except Exception:
        pass

    logger.info(f"[config] LLM updated: {updated}")
    return {"ok": True, "updated": updated, "model": os.environ.get("LLM_MODEL", settings.LLM_MODEL)}


@router.patch("/telegram", summary="Update Telegram bot settings")
async def update_telegram(body: dict, current_user: CurrentUser, db: AsyncSession = Depends(get_db)):
    updated = []

    token = (body.get("bot_token") or "").strip()
    if token and not re.match(r'^\*+', token):
        os.environ["TELEGRAM_BOT_TOKEN"] = token
        updated.append("bot_token")

    webhook_url = (body.get("webhook_url") or "").strip()
    if webhook_url:
        os.environ["TELEGRAM_WEBHOOK_URL"] = webhook_url
        try:
            from app.services.telegram import set_webhook
            await set_webhook(webhook_url)
            updated.append(f"webhook={webhook_url}")
        except Exception as e:
            logger.warning(f"[config] Webhook registration failed: {e}")

    chat_id = (body.get("chat_id") or "").strip()
    if chat_id:
        prefs = current_user.preferences or {}
        current_user.preferences = {**prefs, "telegram_chat_id": chat_id}
        updated.append(f"chat_id={chat_id}")

    return {"ok": True, "updated": updated}


@router.patch("/app", summary="Update app base URL")
async def update_app(body: dict, current_user: CurrentUser):
    updated = []
    if body.get("base_url"):
        url = body["base_url"].strip().rstrip("/")
        os.environ["APP_BASE_URL"] = url
        updated.append(f"base_url={url}")
    return {"ok": True, "updated": updated}


@router.patch("/scheduler", summary="Update scheduler and automode settings")
async def update_scheduler(body: dict, current_user: CurrentUser, db: AsyncSession = Depends(get_db)):
    updated  = []
    prefs    = current_user.preferences or {}
    automode = prefs.get("automode", {})

    user_keys = {"threshold": "threshold", "daily_limit": "limit",
                  "location": "location", "keywords": "keywords",
                  "sources": "sources", "enabled": "enabled"}
    for bk, ck in user_keys.items():
        if bk in body:
            automode[ck] = body[bk]
            updated.append(f"{ck}={body[bk]}")

    current_user.preferences = {**prefs, "automode": automode}

    interval_map = {
        "discovery_hours":  "SCHEDULER_DISCOVERY_HOURS",
        "score_minutes":    "SCHEDULER_SCORE_MINUTES",
        "timeout_minutes":  "SCHEDULER_APPROVAL_TIMEOUT_MINUTES",
        "followup_minutes": "SCHEDULER_FOLLOWUP_MINUTES",
        "min_score_notify": "SCHEDULER_MIN_SCORE_NOTIFY",
    }
    for bk, ek in interval_map.items():
        if bk in body:
            os.environ[ek] = str(body[bk])
            updated.append(f"{ek}={body[bk]}")

    return {"ok": True, "updated": updated, "automode": automode}


@router.patch("/pipeline", summary="Enable or disable pipeline steps")
async def update_pipeline(body: dict, current_user: CurrentUser):
    """
    Toggle individual pipeline steps on/off.
    Changes take effect immediately — no restart needed.
    """
    updated = []
    step_map = {
        "customise_resume":   "PIPELINE_CUSTOMISE_RESUME",
        "cover_letter":       "PIPELINE_COVER_LETTER",
        "recruiter_outreach": "PIPELINE_RECRUITER_OUTREACH",
        "draft_email":        "PIPELINE_DRAFT_EMAIL",
    }
    for key, env_key in step_map.items():
        if key in body:
            val = str(body[key]).lower()
            os.environ[env_key] = val
            updated.append(f"{key}={val}")
            logger.info(f"[config] Pipeline step {key} = {val}")

    return {"ok": True, "updated": updated}


@router.patch("/email", summary="Update SMTP email settings")
async def update_email(body: dict, current_user: CurrentUser):
    updated = []
    for bk, ek in {"smtp_host": "SMTP_HOST", "smtp_port": "SMTP_PORT",
                    "smtp_user": "SMTP_USER", "smtp_pass": "SMTP_PASS"}.items():
        val = (str(body[bk]) if bk in body else "").strip()
        if val and not re.match(r'^\*+', val):
            os.environ[ek] = val
            updated.append(bk)
    return {"ok": True, "updated": updated}


@router.post("/test/llm", summary="Test LLM with a simple prompt")
async def test_llm(body: dict = {}, current_user: CurrentUser = None):
    # Accept model + key directly in body for instant testing without saving first
    model    = body.get("model") or os.environ.get("LLM_MODEL", settings.LLM_MODEL)
    provider = model.split("/")[0] if "/" in model else "openai"

    # If key passed in body, inject it temporarily for this request
    body_key_map = {
        "openai":    body.get("openai_key"),
        "gemini":    body.get("gemini_key"),
        "anthropic": body.get("anthropic_key"),
        "deepseek":  body.get("deepseek_key"),
        "groq":      body.get("groq_key"),
    }
    temp_key = body_key_map.get(provider, "")
    if temp_key and not temp_key.startswith("*"):
        os.environ[f"{provider.upper()}_API_KEY"] = temp_key

    # Check final key in env
    env_key_map = {
        "openai":    os.environ.get("OPENAI_API_KEY",    settings.OPENAI_API_KEY),
        "gemini":    os.environ.get("GEMINI_API_KEY",    settings.GEMINI_API_KEY),
        "anthropic": os.environ.get("ANTHROPIC_API_KEY", settings.ANTHROPIC_API_KEY),
        "deepseek":  os.environ.get("DEEPSEEK_API_KEY",  settings.DEEPSEEK_API_KEY),
        "groq":      os.environ.get("GROQ_API_KEY",       settings.GROQ_API_KEY),
        "cohere":    os.environ.get("COHERE_API_KEY",     settings.COHERE_API_KEY),
    }
    local_providers = {"ollama", "huggingface", "local"}

    if provider not in local_providers:
        api_key = env_key_map.get(provider, "")
        if not api_key:
            return {
                "ok":    False,
                "error": f"No API key found for '{provider}'. Enter your key and click Save first, then Test.",
                "model": model,
            }

    try:
        from app.core.llm import complete, system, user as umsg
        resp = await complete(
            messages=[system("You are a test assistant."), umsg("Reply with exactly: LLM OK")],
            max_tokens=20, temperature=0,
        )
        return {"ok": True, "response": resp, "model": model}
    except Exception as e:
        err = str(e)
        # Make error messages human-readable
        if "401" in err or "invalid_api_key" in err.lower() or "incorrect api key" in err.lower():
            err = f"Invalid API key for {provider}. Please check your key and try again."
        elif "429" in err or "rate_limit" in err.lower():
            err = f"Rate limit hit on {provider}. Wait a moment and try again."
        elif "connection" in err.lower() or "timeout" in err.lower():
            err = f"Could not reach {provider}. Check your internet connection."
        return {"ok": False, "error": err[:200], "model": model}


@router.post("/test/telegram", summary="Send a test Telegram message")
async def test_telegram(body: dict, current_user: CurrentUser):
    chat_id = body.get("chat_id") or (current_user.preferences or {}).get("telegram_chat_id")
    if not chat_id:
        raise HTTPException(422, "chat_id required")
    try:
        from app.services.telegram import send_message
        await send_message(chat_id=chat_id,
            text="🤖 <b>AI Job Copilot</b>\n\nTelegram connection test successful!")
        return {"ok": True, "sent_to": chat_id}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}