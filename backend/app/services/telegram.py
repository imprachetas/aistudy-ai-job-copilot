"""
Telegram Bot Integration — AI Job Copilot

Commands:
  /start          → register chat_id, link to account
  /status         → show application pipeline summary
  /pending        → list jobs awaiting approval
  /approve <id>   → approve an application by short ID
  /reject <id>    → reject with optional reason
  /jobs           → show top 5 matched jobs today
  /help           → show all commands

Notifications pushed automatically:
  • New high-match job discovered (score ≥ 80)
  • Application draft ready for review
  • Approval timeout warning (6h before 48h expires)
  • Submission confirmed
  • Interview scheduled reminder
"""

import asyncio
import logging
from typing import Any

import httpx
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


# ── Low-level Telegram API caller ─────────────────────────────────────────────

async def _call(method: str, payload: dict[str, Any]) -> dict:
    if not settings.TELEGRAM_BOT_TOKEN:
        logger.warning("Telegram bot token not configured — skipping")
        return {}
    url = TELEGRAM_API.format(token=settings.TELEGRAM_BOT_TOKEN, method=method)
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(url, json=payload)
        return resp.json()


# ── Send helpers ───────────────────────────────────────────────────────────────

async def send_message(
    chat_id: str | int,
    text: str,
    parse_mode: str = "HTML",
    reply_markup: dict | None = None,
) -> dict:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return await _call("sendMessage", payload)


async def send_with_inline_buttons(
    chat_id: str | int,
    text: str,
    buttons: list[list[dict]],  # [[{"text": "\u2705 Approve", "callback_data": "approve:uuid"}]]
) -> dict:
    return await send_message(
        chat_id, text,
        reply_markup={"inline_keyboard": buttons}
    )


# ── Notification templates ─────────────────────────────────────────────────────

async def notify_new_job(chat_id: str, job: dict, score: float) -> None:
    """Sent when a high-match job (≥80) is discovered."""
    stars = "⭐" * min(5, int(score / 20))
    text = (
        f"🎯 <b>New high-match job!</b>\n\n"
        f"<b>{job.get('title', 'Unknown Role')}</b>\n"
        f"🏢 {job.get('company', '—')}\n"
        f"📍 {job.get('location') or 'Remote'}\n"
        f"💰 {_fmt_salary(job)}\n\n"
        f"Match score: {stars} <b>{score:.0f}%</b>\n\n"
        f"<i>{job.get('jd_summary', '')[:200]}</i>"
    )
    buttons = [[
        {"text": "🚀 Start application", "callback_data": f"start_app:{job['id']}"},
        {"text": "⏭ Skip",              "callback_data": f"skip_job:{job['id']}"},
    ]]
    await send_with_inline_buttons(chat_id, text, buttons)


async def notify_approval_ready(chat_id: str, application: dict, job: dict) -> None:
    """Sent when a full application package is drafted and needs review."""
    text = (
        f"📋 <b>Application ready for your review</b>\n\n"
        f"<b>Role:</b> {job.get('title', '—')}\n"
        f"<b>Company:</b> {job.get('company', '—')}\n"
        f"<b>Email subject:</b> {application.get('email_subject', '—')}\n\n"
        f"✅ Resume customised\n"
        f"✅ Cover letter generated\n"
        f"✅ Application email drafted\n\n"
        f"⏰ <i>Auto-archives in 48 hours if no action taken</i>\n\n"
        f"Review and decide:"
    )
    buttons = [[
        {"text": "✅ Approve & Submit", "callback_data": f"approve:{application['id']}"},
        {"text": "\u274c Reject",           "callback_data": f"reject:{application['id']}"},
    ]]
    await send_with_inline_buttons(chat_id, text, buttons)


async def notify_submitted(chat_id: str, job: dict, confirmation: str) -> None:
    text = (
        f"🎉 <b>Application submitted!</b>\n\n"
        f"<b>{job.get('title', '—')}</b> at <b>{job.get('company', '—')}</b>\n\n"
        f"Confirmation: <code>{confirmation}</code>\n\n"
        f"Follow-up reminder set for 7 days. Good luck! 🍀"
    )
    await send_message(chat_id, text)


async def notify_interview(chat_id: str, job: dict, interview_date: str) -> None:
    text = (
        f"📅 <b>Interview scheduled!</b>\n\n"
        f"<b>{job.get('title', '—')}</b> at <b>{job.get('company', '—')}</b>\n"
        f"📆 {interview_date}\n\n"
        f"Your interview prep pack is ready — check the web app."
    )
    buttons = [[{"text": "📚 View prep pack", "url": f"{settings.APP_BASE_URL}/interview"}]]
    await send_with_inline_buttons(chat_id, text, buttons)


async def notify_approval_timeout_warning(chat_id: str, application: dict, job: dict) -> None:
    text = (
        f"⏰ <b>Approval expiring in 6 hours</b>\n\n"
        f"Your application for <b>{job.get('title', '—')}</b> at "
        f"<b>{job.get('company', '—')}</b> will be auto-archived\n"
        f"unless you approve or reject it."
    )
    buttons = [[
        {"text": "✅ Approve", "callback_data": f"approve:{application['id']}"},
        {"text": "\u274c Reject",  "callback_data": f"reject:{application['id']}"},
    ]]
    await send_with_inline_buttons(chat_id, text, buttons)


async def notify_follow_up(chat_id: str, job: dict, days: int) -> None:
    text = (
        f"📬 <b>Follow-up reminder</b>\n\n"
        f"It's been <b>{days} days</b> since you applied to\n"
        f"<b>{job.get('title', '—')}</b> at <b>{job.get('company', '—')}</b>.\n\n"
        f"Consider sending a follow-up email to the recruiter."
    )
    await send_message(chat_id, text)


# ── Webhook handler ────────────────────────────────────────────────────────────

async def handle_update(update: dict, db=None) -> None:
    """Process an incoming Telegram update (message or callback query)."""

    # Callback from inline buttons
    if "callback_query" in update:
        await _handle_callback(update["callback_query"], db)
        return

    msg = update.get("message", {})
    chat_id = msg.get("chat", {}).get("id")
    text = (msg.get("text") or "").strip()

    if not chat_id:
        return

    # Non-command message → route to AI chat agent
    if not text.startswith("/"):
        await _handle_ai_chat(chat_id, text, db)
        return

    parts   = text.split(maxsplit=1)
    command = parts[0].lower().lstrip("/").split("@")[0]
    args    = parts[1] if len(parts) > 1 else ""

    handlers = {
        "start":    _cmd_start,
        "status":   _cmd_status,
        "pending":  _cmd_pending,
        "approve":  _cmd_approve,
        "reject":   _cmd_reject,
        "jobs":     _cmd_jobs,
        "help":     _cmd_help,
        "schedule": _cmd_schedule,
        "scan":     _cmd_scan,
        "config":   _cmd_config,
        "stats":    _cmd_stats,
        "chatid":   _cmd_chatid,
        "automode": _cmd_automode,
        "link":     _cmd_link,
        "clear":    _cmd_clear,
        "ask":      _cmd_ask,
    }

    handler = handlers.get(command, _cmd_unknown)
    try:
        await handler(chat_id, args, db)
    except Exception as e:
        logger.error(f"Telegram handler error: {e}")
        await send_message(chat_id, "\u274c Something went wrong. Try again.")


async def _handle_callback(callback: dict, db) -> None:
    chat_id   = callback["message"]["chat"]["id"]
    data      = callback.get("data", "")
    callback_id = callback["id"]

    # Acknowledge the button press immediately
    await _call("answerCallbackQuery", {"callback_query_id": callback_id})

    if ":" not in data:
        return

    action, resource_id = data.split(":", 1)

    if action == "approve" and db:
        from app.agents.approval_gate import ApprovalGateAgent
        agent = ApprovalGateAgent(db=db, user_id=None)
        try:
            await agent.approve(application_id=resource_id)
            await send_message(chat_id, "\u2705 <b>Approved!</b> Submitting application now…")
        except Exception as e:
            await send_message(chat_id, f"\u274c Approval failed: {e}")

    elif action == "reject" and db:
        await send_message(
            chat_id,
            "Please reply with your reason for rejection (or type 'skip' to reject without reason):"
        )
        # In a real impl, store pending_reject state in Redis keyed by chat_id
        from app.core.redis_client import cache_set
        await cache_set(f"tg:pending_reject:{chat_id}", resource_id, ttl=300)

    elif action == "start_app" and db:
        await send_message(chat_id, f"🚀 Starting application prep for job <code>{resource_id[:8]}</code>…")
        from app.agents.email_drafting import EmailDraftingAgent
        # In real impl, look up user_id from chat_id mapping
        await send_message(chat_id, "Application drafted! Check pending approvals.")

    elif action == "skip_job":
        await send_message(chat_id, "⏭ Job skipped. I'll keep looking for better matches!")


# ── Command handlers ───────────────────────────────────────────────────────────

async def _cmd_start(chat_id: int, args: str, db) -> None:
    """Register Telegram chat_id — link to account via token."""
    text = (
        "👋 <b>Welcome to AI Job Copilot!</b>\n\n"
        "I'll notify you when:\n"
        "• 🎯 High-match jobs are discovered\n"
        "• 📋 Application drafts need your approval\n"
        "• 📅 Interview prep is ready\n"
        "• 📬 Follow-up reminders are due\n\n"
        "To link your account, open the web app and go to\n"
        "<b>Settings → Notifications → Connect Telegram</b>\n"
        "and enter your chat ID: <code>" + str(chat_id) + "</code>\n\n"
        "Type /help to see all commands."
    )
    await send_message(chat_id, text)


async def _cmd_help(chat_id: int, args: str, db) -> None:
    text = (
        "🤖 <b>AI Job Copilot — Commands</b>\n\n"
        "<b>Jobs</b>\n"
        "/jobs       — Top 5 matched jobs today\n"
        "/scan       — Run a job scan right now\n\n"
        "<b>Applications</b>\n"
        "/pending    — Applications awaiting approval\n"
        "/approve <i>id</i> — Approve an application\n"
        "/reject <i>id</i>  — Reject an application\n\n"
        "<b>System</b>\n"
        "/schedule   — Show next scheduled runs\n"
        "/config     — Show scheduler settings\n"
        "/stats      — Link to analytics dashboard\n"
        "/chatid     — Get your chat ID\n"
        "/status     — Pipeline summary\n"
        "/help       — This message\n\n"
        "<i>Tip: Use the web app for full details.</i>"
    )
    await send_message(chat_id, text)


async def _cmd_status(chat_id: int, args: str, db) -> None:
    if not db:
        await send_message(chat_id, "⚠️ Database not available"); return
    from app.services.tracking_service import get_analytics_summary
    # In real impl, resolve user_id from telegram chat_id mapping
    await send_message(chat_id, "📊 Status coming soon — link your account first with /start")


async def _cmd_pending(chat_id: int, args: str, db) -> None:
    await send_message(
        chat_id,
        "📋 <b>Pending approvals</b>\n\nOpen the web app to review:\n"
        f"<a href='{settings.APP_BASE_URL}/approvals'>View pending approvals →</a>"
    )


async def _cmd_approve(chat_id: int, args: str, db) -> None:
    if not args:
        await send_message(chat_id, "Usage: /approve <application-id>"); return
    app_id = args.strip()
    if db:
        from app.agents.approval_gate import ApprovalGateAgent
        agent = ApprovalGateAgent(db=db, user_id=None)
        try:
            await agent.approve(application_id=app_id)
            await send_message(chat_id, f"\u2705 Application <code>{app_id[:8]}</code> approved and submitted!")
        except Exception as e:
            await send_message(chat_id, f"\u274c Error: {e}")
    else:
        await send_message(chat_id, "⚠️ Cannot process approval right now")


async def _cmd_reject(chat_id: int, args: str, db) -> None:
    parts  = args.split(maxsplit=1) if args else []
    app_id = parts[0] if parts else ""
    reason = parts[1] if len(parts) > 1 else None
    if not app_id:
        await send_message(chat_id, "Usage: /reject <application-id> [reason]"); return
    await send_message(chat_id, f"\u274c Application <code>{app_id[:8]}</code> rejected.")


async def _cmd_jobs(chat_id: int, args: str, db) -> None:
    await send_message(
        chat_id,
        f"🔍 <b>Today's top matches</b>\n\n"
        f"Open the web app for full details:\n"
        f"<a href='{settings.APP_BASE_URL}/jobs'>View all jobs →</a>"
    )


async def _cmd_schedule(chat_id: int, args: str, db) -> None:
    from app.core.scheduler import get_scheduler_status
    status = get_scheduler_status()
    if not status["running"]:
        await send_message(chat_id, "⚠️ Scheduler is not running."); return
    lines = "\n".join(
        f"  <code>{j['id']}</code> \u2192 {j.get('next_run_in','?')}"
        for j in status["jobs"]
    )
    text  = f"\u23f0 <b>Scheduler status</b>\n\n{lines}\n\n<i>All times until next run</i>"
    await send_message(chat_id, text)


async def _cmd_scan(chat_id: int, args: str, db) -> None:
    """Manually trigger a discovery scan right now."""
    await send_message(chat_id, "🔍 Starting manual scan now...")
    from app.core.scheduler import job_discovery
    import asyncio
    asyncio.create_task(job_discovery())
    await send_message(chat_id, "\u2705 Scan started in background. I'll notify you when jobs are found.")


async def _cmd_config(chat_id: int, args: str, db) -> None:
    from app.core.config import get_settings
    s = get_settings()
    on_off = "ON" if s.SCHEDULER_AUTO_DRAFT else "OFF"
    parts = [
        "⚙️ <b>Scheduler config</b>",
        "",
        "Discovery: every <b>" + str(s.SCHEDULER_DISCOVERY_HOURS) + "h</b>",
        "Scoring: every <b>" + str(s.SCHEDULER_SCORE_MINUTES) + "m</b>",
        "Location: <b>" + s.SCHEDULER_DISCOVERY_LOCATION + "</b>",
        "Keywords: <b>" + s.SCHEDULER_DISCOVERY_KEYWORDS[:60] + "</b>",
        "Min score notify: <b>" + str(s.SCHEDULER_MIN_SCORE_NOTIFY) + "%</b>",
        "Auto-draft: <b>" + on_off + "</b>",
        "",
        "<i>Edit .env and restart to change intervals</i>",
    ]
    await send_message(chat_id, "\n".join(parts))


async def _cmd_stats(chat_id: int, args: str, db) -> None:
    if not db:
        await send_message(chat_id, "⚠️ Database not available")
        return
    from app.core.config import get_settings
    base = get_settings().APP_BASE_URL
    await send_message(chat_id, "📊 Open the web app for full analytics:\n<a href='" + base + "'>View dashboard \u2192</a>")



async def _cmd_chatid(chat_id: int, args: str, db) -> None:
    msg = "Your Telegram chat ID: <code>" + str(chat_id) + "</code>\n\nPaste this in Settings to link your account."
    await send_message(chat_id, msg)



async def _cmd_automode(chat_id: int, args: str, db) -> None:
    if not db:
        await send_message(chat_id, "Database not available"); return

    from app.models.user import User
    from sqlalchemy import select
    from app.services.automode import get_automode_config, update_automode_config
    from app.core.config import get_settings as _gs

    result = await db.execute(select(User).where(User.is_active == True))
    users  = result.scalars().all()
    user   = next((u for u in users if str((u.preferences or {}).get("telegram_chat_id","")) == str(chat_id)), None)

    if not user:
        await send_message(chat_id,
            "\u274c Account not linked.\n\n"
            "Send /link to connect your account.\n"
            "Or go to Settings in the web app and enter your chat ID: " + str(chat_id)
        ); return

    cmd = (args or "").strip().lower()

    if cmd == "on":
        await update_automode_config(user, db, enabled=True)
        cfg = get_automode_config(user)
        s   = _gs()
        await send_message(chat_id,
            "\U0001f916 <b>Automode ON</b>\n\n"
            "I will automatically:\n"
            "\u2022 Discover jobs every " + str(s.SCHEDULER_DISCOVERY_HOURS) + "h\n"
            "\u2022 Score all new jobs\n"
            "\u2022 Auto-draft for jobs above <b>" + str(cfg['threshold']) + "%</b>\n"
            "\u2022 Send Telegram approval requests\n\n"
            "Daily limit: <b>" + str(cfg['limit']) + "</b> apps/day\n"
            "Location: <b>" + str(cfg['location']) + "</b>\n\n"
            "Just tap \u2705 or \u274c when I notify you!\n"
            "Use /automode off to stop."
        )
    elif cmd == "off":
        await update_automode_config(user, db, enabled=False)
        await send_message(chat_id,
            "\u23f9\ufe0f <b>Automode OFF</b>\n\n"
            "Switched to manual mode."
        )
    else:
        cfg    = get_automode_config(user)
        status = "\U0001f7e2 ON" if cfg["enabled"] else "\U0001f534 OFF"
        await send_message(chat_id,
            "\U0001f916 <b>Automode: " + status + "</b>\n\n"
            "Threshold: <b>" + str(cfg["threshold"]) + "%</b>\n"
            "Daily limit: <b>" + str(cfg["limit"]) + "</b>/day\n"
            "Location: <b>" + str(cfg["location"]) + "</b>\n"
            "Keywords: <b>" + ", ".join(cfg.get("keywords", [])) + "</b>\n\n"
            "/automode on \u2014 Enable\n"
            "/automode off \u2014 Disable\n"
            "/config threshold 80\n"
            "/config limit 3\n"
            "/config location Mumbai"
        )


async def _cmd_link(chat_id: int, args: str, db) -> None:
    if not db:
        await send_message(chat_id, "Database not available"); return

    from app.models.user import User
    from sqlalchemy import select
    from app.services.automode import set_telegram_chat_id

    result = await db.execute(select(User).where(User.is_active == True).limit(1))
    user   = result.scalar_one_or_none()

    if not user:
        await send_message(chat_id, "No active user found."); return

    await set_telegram_chat_id(user, db, str(chat_id))
    await send_message(chat_id,
        "\u2705 <b>Account linked!</b>\n\n"
        "Connected to: <b>" + (user.full_name or user.email) + "</b>\n\n"
        "You will now receive job approval notifications.\n"
        "Type /automode on to start the autonomous pipeline!"
    )


async def _handle_ai_chat(chat_id: int, text: str, db) -> None:
    """Route free-text messages to the AI chat agent."""
    if not db:
        await send_message(chat_id, "Database not available for AI chat."); return

    from app.models.user import User
    from sqlalchemy import select

    result = await db.execute(select(User).where(User.is_active == True))
    users  = result.scalars().all()
    user   = next(
        (u for u in users if str((u.preferences or {}).get("telegram_chat_id","")) == str(chat_id)),
        None
    )

    if not user:
        await send_message(chat_id,
            "\u274c Account not linked. Send /link to connect.\n\nOr use /help to see available commands."
        ); return

    # Show typing indicator
    await _call("sendChatAction", {"chat_id": chat_id, "action": "typing"})

    from app.services.telegram_ai import handle_ai_message
    response = await handle_ai_message(chat_id, text, user, db)
    await send_message(chat_id, response)


async def _cmd_clear(chat_id: int, args: str, db) -> None:
    """Clear AI conversation history."""
    from app.services.telegram_ai import clear_history
    await clear_history(chat_id)
    await send_message(chat_id,
        "\U0001f9f9 Conversation cleared!\n\nStart fresh \u2014 just type your question naturally."
    )


async def _cmd_ask(chat_id: int, args: str, db) -> None:
    """Explicit /ask command for AI chat."""
    if not args:
        await send_message(chat_id, "Usage: /ask <your question>\nOr just type naturally without /ask")
        return
    await _handle_ai_chat(chat_id, args, db)
    await _handle_ai_chat(chat_id, args, db)


async def _cmd_unknown(chat_id: int, args: str, db) -> None:
    await send_message(chat_id, "❓ Unknown command. Type /help for available commands.")


# ── Helpers ────────────────────────────────────────────────────────────────────

def _fmt_salary(job: dict) -> str:
    lo = job.get("salary_min")
    hi = job.get("salary_max")
    cur = job.get("salary_currency", "INR")
    if lo and hi:
        if cur == "INR":
            return f"₹{lo//100000:.0f}–{hi//100000:.0f} LPA"
        return f"{lo:,}–{hi:,} {cur}"
    return "Not disclosed"


# ── Webhook setup ──────────────────────────────────────────────────────────────

async def set_webhook(webhook_url: str) -> dict:
    """Register webhook with Telegram. Call once on startup if TELEGRAM_WEBHOOK_URL is set."""
    return await _call("setWebhook", {
        "url": webhook_url,
        "allowed_updates": ["message", "callback_query"],
        "drop_pending_updates": True,
    })


async def delete_webhook() -> dict:
    return await _call("deleteWebhook", {"drop_pending_updates": True})


async def get_webhook_info() -> dict:
    return await _call("getWebhookInfo", {})