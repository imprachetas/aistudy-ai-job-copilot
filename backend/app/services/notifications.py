"""
Unified notification dispatcher.
Reads user.notification_channels and fans out to all configured channels.
"""

import logging
from typing import Any

from app.core.config import get_settings
from app.core.redis_client import notify_user, broadcast_app_status

settings = get_settings()
logger = logging.getLogger(__name__)


async def dispatch(
    user_id: str,
    event: str,
    payload: dict[str, Any],
    telegram_chat_id: str | None = None,
    channels: list[str] | None = None,
) -> None:
    """
    Fan out a notification to all enabled channels.

    Args:
        user_id:           DB user UUID
        event:             event key e.g. "approval_ready", "new_job", "submitted"
        payload:           dict with job/application data
        telegram_chat_id:  Telegram chat ID if linked
        channels:          override channel list (default: all enabled in settings)
    """
    active = channels or ["web", "email", "telegram", "whatsapp"]

    # ── Web (Redis pub/sub → WebSocket) ──────────────────────────────────────
    if "web" in active:
        try:
            await notify_user(user_id, {"event": event, **payload})
        except Exception as e:
            logger.warning(f"Web notification failed: {e}")

    # ── Email ─────────────────────────────────────────────────────────────────
    if "email" in active and settings.SMTP_USER:
        try:
            await _send_email(event, payload)
        except Exception as e:
            logger.warning(f"Email notification failed: {e}")

    # ── Telegram ──────────────────────────────────────────────────────────────
    if "telegram" in active and telegram_chat_id and settings.TELEGRAM_BOT_TOKEN:
        try:
            await _send_telegram(event, payload, telegram_chat_id)
        except Exception as e:
            logger.warning(f"Telegram notification failed: {e}")

    # ── WhatsApp ──────────────────────────────────────────────────────────────
    if "whatsapp" in active and settings.WHATSAPP_TOKEN:
        try:
            await _send_whatsapp(event, payload)
        except Exception as e:
            logger.warning(f"WhatsApp notification failed: {e}")


async def _send_telegram(event: str, payload: dict, chat_id: str) -> None:
    from app.services import telegram as tg
    job = payload.get("job", {})
    app = payload.get("application", {})

    if event == "new_job":
        await tg.notify_new_job(chat_id, job, payload.get("score", 0))
    elif event == "approval_ready":
        await tg.notify_approval_ready(chat_id, app, job)
    elif event == "submitted":
        await tg.notify_submitted(chat_id, job, payload.get("confirmation", ""))
    elif event == "interview_scheduled":
        await tg.notify_interview(chat_id, job, payload.get("interview_date", ""))
    elif event == "approval_timeout_warning":
        await tg.notify_approval_timeout_warning(chat_id, app, job)
    elif event == "follow_up":
        await tg.notify_follow_up(chat_id, job, payload.get("days", 7))


async def _send_email(event: str, payload: dict) -> None:
    import aiosmtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    if not settings.SMTP_USER or not settings.SMTP_PASS:
        return

    subjects = {
        "new_job":       "🎯 New high-match job found",
        "approval_ready":"📋 Application ready for your review",
        "submitted":     "🎉 Application submitted!",
        "follow_up":     "📬 Follow-up reminder",
    }
    subject = subjects.get(event, "AI Job Copilot notification")
    body = _build_email_body(event, payload)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = settings.SMTP_USER
    msg["To"]      = settings.SMTP_USER
    msg.attach(MIMEText(body, "html"))

    await aiosmtplib.send(
        msg,
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USER,
        password=settings.SMTP_PASS,
        start_tls=True,
    )


def _build_email_body(event: str, payload: dict) -> str:
    job = payload.get("job", {})
    app = payload.get("application", {})
    base = settings.APP_BASE_URL

    if event == "approval_ready":
        return f"""
        <h2>Application ready for review</h2>
        <p><strong>Role:</strong> {job.get('title', '—')}</p>
        <p><strong>Company:</strong> {job.get('company', '—')}</p>
        <p><a href="{base}/approvals">Review and approve →</a></p>
        """
    if event == "new_job":
        return f"""
        <h2>New high-match job: {job.get('title', '—')}</h2>
        <p><strong>Company:</strong> {job.get('company', '—')}</p>
        <p><strong>Score:</strong> {payload.get('score', 0):.0f}%</p>
        <p><a href="{base}/jobs">View all jobs →</a></p>
        """
    return f"<p>Event: {event}</p><p><a href='{base}'>Open app →</a></p>"


async def _send_whatsapp(event: str, payload: dict) -> None:
    import httpx
    if not settings.WHATSAPP_TOKEN or not settings.WHATSAPP_PHONE_ID:
        return
    job = payload.get("job", {})
    body = f"AI Job Copilot: {event} — {job.get('title', '')} at {job.get('company', '')}"
    url = f"https://graph.facebook.com/v18.0/{settings.WHATSAPP_PHONE_ID}/messages"
    async with httpx.AsyncClient() as client:
        await client.post(url, json={
            "messaging_product": "whatsapp",
            "to": settings.WHATSAPP_TO_NUMBER,
            "type": "text",
            "text": {"body": body},
        }, headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"})
