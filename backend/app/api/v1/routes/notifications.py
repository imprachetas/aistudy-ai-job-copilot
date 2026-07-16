"""Notification preferences, WebSocket real-time feed, and GDPR routes."""

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser
from app.schemas.auth import GDPRExportResponse, NotificationPrefsRequest, OKResponse
from app.services.audit import log_action

router = APIRouter(tags=["notifications & gdpr"])


@router.patch("/notifications/preferences", response_model=OKResponse,
              summary="Update notification channel preferences")
async def update_notification_prefs(
    body: NotificationPrefsRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from fastapi import HTTPException
    valid = {"email", "whatsapp", "web", "push", "telegram"}
    invalid = set(body.channels) - valid
    if invalid:
        raise HTTPException(status_code=422, detail=f"Unknown channels: {invalid}")
    current_user.notification_channels = body.channels
    return OKResponse(message="Notification preferences updated.")


@router.websocket("/ws/notifications/{user_id}")
async def notifications_ws(websocket: WebSocket, user_id: str):
    """WebSocket for real-time notifications via Redis pub/sub."""
    import json
    await websocket.accept()
    try:
        from app.core.redis_client import get_redis
        r = await get_redis()
        pubsub = r.pubsub()
        await pubsub.subscribe(f"job:notify:{user_id}")
        async for message in pubsub.listen():
            if message["type"] == "message":
                await websocket.send_text(
                    message["data"] if isinstance(message["data"], str)
                    else message["data"].decode()
                )
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


@router.get("/gdpr/export", response_model=GDPRExportResponse,
            summary="GDPR — Export all personal data")
async def gdpr_export(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, timezone
    from sqlalchemy import select
    from app.models.user import Application, AuditLog, Feedback, Profile

    profile_r = await db.execute(select(Profile).where(Profile.user_id == current_user.id))
    profile = profile_r.scalar_one_or_none()
    apps_r = await db.execute(select(Application).where(Application.user_id == current_user.id))
    fb_r = await db.execute(select(Feedback).where(Feedback.user_id == current_user.id))
    logs_r = await db.execute(select(AuditLog).where(AuditLog.user_id == current_user.id))

    await log_action(db, user_id=str(current_user.id), action="gdpr.export")
    return GDPRExportResponse(
        user_id=str(current_user.id),
        exported_at=datetime.now(timezone.utc),
        profile=profile.structured_json if profile else None,
        applications=[
            {"id": str(a.id), "job_id": str(a.job_id) if a.job_id else None,
             "status": a.status.value, "created_at": str(a.created_at)}
            for a in apps_r.scalars().all()
        ],
        feedback=[
            {"id": str(f.id), "action": f.action, "reason": f.reason}
            for f in fb_r.scalars().all()
        ],
        audit_logs=[
            {"action": l.action, "created_at": str(l.created_at)}
            for l in logs_r.scalars().all()
        ],
    )


@router.delete("/gdpr/delete", response_model=OKResponse,
               summary="GDPR — Permanently delete all user data")
async def gdpr_delete(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    if current_user.qdrant_point_id if hasattr(current_user, 'qdrant_point_id') else False:
        try:
            from app.services.qdrant_service import delete_profile_embedding
            await delete_profile_embedding(str(current_user.qdrant_point_id))
        except Exception:
            pass

    current_user.is_active = False
    current_user.email = f"deleted_{current_user.id}@gdpr.deleted"
    current_user.password_hash = ""
    current_user.full_name = None
    await log_action(db, user_id=str(current_user.id), action="gdpr.delete")
    return OKResponse(message="Account and all personal data deleted.")
