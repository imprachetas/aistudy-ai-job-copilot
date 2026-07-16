"""
Redis client wrapping all event-contract operations defined in project spec.

Contract:
  XADD  jobs:stream          → job discovered
  XADD  jobs:scored          → match score computed
  XADD  jobs:ranked          → ranked list updated
  LPUSH approval:queue       → application package ready for review
  SETEX approval:{id} 172800 → 48h timeout token
  PUBLISH job:notify:{uid}   → push notification to user
  PUBLISH app:status:{id}    → status change broadcast to UI
"""

import json
from typing import Any

import redis.asyncio as aioredis

from app.core.config import get_settings

settings = get_settings()

_redis: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis:
        await _redis.aclose()
        _redis = None


# ── Stream helpers ────────────────────────────────────────────────────────────

async def stream_add(stream: str, data: dict[str, Any]) -> str:
    r = await get_redis()
    return await r.xadd(stream, {k: json.dumps(v) for k, v in data.items()})


async def stream_read(stream: str, last_id: str = "0", count: int = 10) -> list[dict]:
    r = await get_redis()
    entries = await r.xread({stream: last_id}, count=count, block=0)
    results = []
    for _, messages in entries:
        for msg_id, fields in messages:
            results.append({"id": msg_id, **{k: json.loads(v) for k, v in fields.items()}})
    return results


# ── Job event helpers ─────────────────────────────────────────────────────────

async def publish_job_discovered(job_data: dict[str, Any]) -> str:
    return await stream_add(settings.REDIS_STREAM_JOBS_DISCOVERED, job_data)


async def publish_job_scored(job_id: str, score_data: dict[str, Any]) -> str:
    return await stream_add(settings.REDIS_STREAM_JOBS_SCORED, {"job_id": job_id, **score_data})


async def publish_job_ranked(ranked_ids: list[str], user_id: str) -> str:
    return await stream_add(settings.REDIS_STREAM_JOBS_RANKED, {
        "user_id": user_id, "ranked_ids": ranked_ids
    })


# ── Approval queue ────────────────────────────────────────────────────────────

async def enqueue_approval(application_id: str) -> None:
    r = await get_redis()
    await r.lpush(settings.REDIS_QUEUE_APPROVAL, application_id)
    # Set 48-hour timeout token
    await r.setex(
        f"approval:{application_id}",
        settings.REDIS_APPROVAL_TTL_SECONDS,
        "pending",
    )


async def dequeue_approval(timeout: int = 0) -> str | None:
    """Blocking pop — agent waits for next approval task."""
    r = await get_redis()
    result = await r.brpop(settings.REDIS_QUEUE_APPROVAL, timeout=timeout)
    return result[1] if result else None


async def get_approval_status(application_id: str) -> str | None:
    r = await get_redis()
    return await r.get(f"approval:{application_id}")


async def set_approval_status(application_id: str, status: str) -> None:
    r = await get_redis()
    await r.set(f"approval:{application_id}", status)


async def expire_approval(application_id: str) -> None:
    r = await get_redis()
    await r.delete(f"approval:{application_id}")


# ── Pub/sub notifications ─────────────────────────────────────────────────────

async def notify_user(user_id: str, payload: dict[str, Any]) -> int:
    r = await get_redis()
    return await r.publish(f"job:notify:{user_id}", json.dumps(payload))


async def broadcast_app_status(application_id: str, status: str, extra: dict | None = None) -> int:
    r = await get_redis()
    payload = {"application_id": application_id, "status": status, **(extra or {})}
    return await r.publish(f"app:status:{application_id}", json.dumps(payload))


# ── Session / rate-limit cache ────────────────────────────────────────────────

async def cache_set(key: str, value: Any, ttl: int | None = None) -> None:
    r = await get_redis()
    if ttl:
        await r.setex(key, ttl, json.dumps(value))
    else:
        await r.set(key, json.dumps(value))


async def cache_get(key: str) -> Any | None:
    r = await get_redis()
    raw = await r.get(key)
    return json.loads(raw) if raw else None


async def cache_delete(key: str) -> None:
    r = await get_redis()
    await r.delete(key)
