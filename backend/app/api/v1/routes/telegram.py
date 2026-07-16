"""Telegram Bot routes — webhook, setup, test."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import get_settings
from app.core.security import CurrentUser

settings = get_settings()
router = APIRouter(prefix="/telegram", tags=["telegram"])


@router.post("/webhook", include_in_schema=False)
async def telegram_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    if not settings.TELEGRAM_BOT_TOKEN:
        raise HTTPException(400, "Telegram not configured")
    update = await request.json()
    from app.services.telegram import handle_update
    await handle_update(update, db=db)
    return {"ok": True}


@router.get("/info", summary="Get Telegram webhook info")
async def telegram_info(current_user: CurrentUser):
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"configured": False, "message": "Set TELEGRAM_BOT_TOKEN in .env"}
    from app.services.telegram import get_webhook_info
    info = await get_webhook_info()
    return {"configured": True, **info}


@router.post("/setup", summary="Register webhook URL with Telegram")
async def telegram_setup(
    body: dict,
    current_user: CurrentUser,
):
    if not settings.TELEGRAM_BOT_TOKEN:
        raise HTTPException(400, "TELEGRAM_BOT_TOKEN not set in .env")
    webhook_url = body.get("webhook_url") or settings.TELEGRAM_WEBHOOK_URL
    if not webhook_url:
        raise HTTPException(422, "webhook_url required")
    from app.services.telegram import set_webhook
    return await set_webhook(webhook_url)


@router.delete("/setup", summary="Remove Telegram webhook")
async def telegram_delete_webhook(current_user: CurrentUser):
    from app.services.telegram import delete_webhook
    return await delete_webhook()


@router.post("/test", summary="Send a test Telegram message")
async def telegram_test(
    body: dict,
    current_user: CurrentUser,
):
    if not settings.TELEGRAM_BOT_TOKEN:
        raise HTTPException(400, "TELEGRAM_BOT_TOKEN not set in .env")
    chat_id = body.get("chat_id")
    if not chat_id:
        raise HTTPException(422, "chat_id required")
    from app.services.telegram import send_message
    return await send_message(
        chat_id=chat_id,
        text=body.get("message", "🤖 AI Job Copilot — Telegram integration working!"),
    )


@router.post("/notify-test", summary="Send a sample approval notification")
async def telegram_notify_test(
    body: dict,
    current_user: CurrentUser,
):
    chat_id = body.get("chat_id")
    if not chat_id:
        raise HTTPException(422, "chat_id required")
    from app.services.telegram import notify_approval_ready
    await notify_approval_ready(
        chat_id=chat_id,
        application={"id": "test-app-uuid-0001", "email_subject": "Application for Senior Java Developer"},
        job={"title": "Senior Java Developer", "company": "Razorpay", "location": "Bangalore"},
    )
    return {"ok": True, "message": "Test notification sent"}
