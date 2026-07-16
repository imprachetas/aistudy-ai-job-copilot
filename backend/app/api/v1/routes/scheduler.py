"""
Scheduler management routes.

GET  /api/v1/scheduler/status         — show all jobs and next run times
POST /api/v1/scheduler/trigger/{id}   — manually trigger a job now
GET  /api/v1/scheduler/config         — show scheduler config
PATCH /api/v1/scheduler/config        — update intervals (restarts affected jobs)
POST /api/v1/scheduler/pause          — pause all jobs
POST /api/v1/scheduler/resume         — resume all jobs
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser
from app.core.config import get_settings

settings = get_settings()
router   = APIRouter(prefix="/scheduler", tags=["scheduler"])

VALID_JOB_IDS = {
    "job_discovery",
    "job_scoring",
    "approval_timeout",
    "followup_reminders",
    "daily_stats",
}


@router.get("/status", summary="Get scheduler status and next run times")
async def scheduler_status(current_user: CurrentUser):
    from app.core.scheduler import get_scheduler_status
    return get_scheduler_status()


@router.post("/trigger/{job_id}", summary="Manually trigger a scheduled job right now")
async def trigger_job(
    job_id: str,
    current_user: CurrentUser,
):
    if job_id not in VALID_JOB_IDS:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown job '{job_id}'. Valid: {sorted(VALID_JOB_IDS)}",
        )
    from app.core.scheduler import trigger_job_now
    return await trigger_job_now(job_id)


@router.get("/config", summary="Show current scheduler configuration")
async def get_config(current_user: CurrentUser):
    return {
        "enabled":                  settings.SCHEDULER_ENABLED,
        "discovery_every_hours":    settings.SCHEDULER_DISCOVERY_HOURS,
        "scoring_every_minutes":    settings.SCHEDULER_SCORE_MINUTES,
        "timeout_check_minutes":    settings.SCHEDULER_APPROVAL_TIMEOUT_MINUTES,
        "followup_check_minutes":   settings.SCHEDULER_FOLLOWUP_MINUTES,
        "discovery_keywords":       settings.SCHEDULER_DISCOVERY_KEYWORDS,
        "discovery_location":       settings.SCHEDULER_DISCOVERY_LOCATION,
        "discovery_sources":        settings.SCHEDULER_DISCOVERY_SOURCES,
        "min_score_notify":         settings.SCHEDULER_MIN_SCORE_NOTIFY,
        "auto_draft":               settings.SCHEDULER_AUTO_DRAFT,
        "daily_app_limit":          settings.SCHEDULER_DAILY_APP_LIMIT,
    }


@router.patch("/config", summary="Update scheduler config (persisted to user preferences)")
async def update_config(
    body: dict,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """
    Update scheduler preferences per user.
    Stored in user.preferences['scheduler'] so each user can have different settings.
    """
    prefs = current_user.preferences or {}
    sched_prefs = prefs.get("scheduler", {})

    allowed_keys = {
        "discovery_keywords", "discovery_location", "discovery_sources",
        "min_score_notify", "auto_draft", "daily_app_limit",
    }
    for key, val in body.items():
        if key in allowed_keys:
            sched_prefs[key] = val

    current_user.preferences = {**prefs, "scheduler": sched_prefs}
    return {"ok": True, "scheduler": sched_prefs}


@router.post("/pause", summary="Pause all scheduled jobs")
async def pause_scheduler(current_user: CurrentUser):
    from app.core.scheduler import get_scheduler
    sched = get_scheduler()
    if sched.running:
        sched.pause()
        return {"ok": True, "message": "Scheduler paused"}
    return {"ok": False, "message": "Scheduler not running"}


@router.post("/resume", summary="Resume paused scheduled jobs")
async def resume_scheduler(current_user: CurrentUser):
    from app.core.scheduler import get_scheduler
    sched = get_scheduler()
    if sched.running:
        sched.resume()
        return {"ok": True, "message": "Scheduler resumed"}
    return {"ok": False, "message": "Scheduler not running"}


@router.post("/pipeline/run",
    summary="Trigger LangGraph 6-node pipeline",
    description="""
Runs the complete **LangGraph StateGraph** synchronously for the current user.

**Graph nodes executed in order:**
1. `discover_jobs` — scrapes all configured sources with Playwright adapters
2. `score_jobs` — saves jobs to DB, runs 8-factor scoring with LLM why-match
3. `rank_jobs` — applies recency decay formula to rank_score
4. `filter_threshold` — conditional split: score >= threshold → apply, else → skip
5. `process_application` — runs Agents 7→8→10→11 for each qualifying job
6. `build_summary` — aggregates results into summary dict

**Checkpointing:** MemorySaver stores state after each node. If interrupted, can resume.

**Keywords:** if not provided, auto-derived from top profile skills (confidence-sorted).

Returns the full summary immediately (synchronous — not background task).
    """)
async def run_pipeline_now(
    body: dict,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """
    Manually trigger the full LangGraph pipeline for the current user.
    Runs synchronously so you can see results immediately in the response.
    """
    import logging
    logger = logging.getLogger(__name__)

    from app.workflows.job_pipeline import run_pipeline
    from app.services.automode import (
        get_automode_config_with_profile, _get_daily_application_count
    )

    # Use profile-based config — keywords come from user's actual skills
    config      = await get_automode_config_with_profile(current_user, db)
    daily_count = await _get_daily_application_count(str(current_user.id), db)

    # Body params override profile defaults (for manual testing)
    keywords  = body.get("keywords")  or config.get("keywords",  ["Java", "Spring Boot"])
    location  = body.get("location")  or config.get("location",  "Bangalore")
    sources   = body.get("sources")   or config.get("sources",   ["naukri", "linkedin"])
    threshold = float(body.get("threshold") or config.get("threshold", 75.0))
    limit     = int(config.get("limit", 5))

    logger.info(
        f"[pipeline/run] Starting for user {current_user.id} | "
        f"threshold={threshold}% | keywords={keywords} | location={location}"
    )

    try:
        # Run directly (not in background) so logs appear immediately
        summary = await run_pipeline(
            user_id     = str(current_user.id),
            keywords    = keywords,
            location    = location,
            sources     = sources,
            threshold   = threshold,
            daily_limit = limit,
            daily_count = daily_count,
            db          = db,
        )
        logger.info(f"[pipeline/run] Complete: {summary}")
        return {"ok": True, "summary": summary, "config": config}

    except Exception as e:
        logger.error(f"[pipeline/run] Failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))