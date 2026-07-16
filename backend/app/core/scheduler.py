"""
APScheduler — Autonomous background jobs for AI Job Copilot.

Jobs:
  1. job_discovery      — every N hours (default 6h)
  2. job_scoring        — every N minutes (default 60m)
  3. approval_timeout   — every N minutes (default 30m) — archives 48h-expired approvals
  4. followup_reminders — every N minutes (default 120m) — sends follow-up nudges
  5. daily_stats        — every day at 8am — sends summary to Telegram
"""

import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from app.core.config import get_settings

logger   = logging.getLogger(__name__)
settings = get_settings()

_scheduler: AsyncIOScheduler | None = None


# ── Scheduler lifecycle ────────────────────────────────────────────────────────

def get_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")
    return _scheduler


async def start_scheduler() -> None:
    if not settings.SCHEDULER_ENABLED:
        logger.info("[scheduler] Disabled via SCHEDULER_ENABLED=false")
        return

    sched = get_scheduler()

    # ── Job 1: Discovery every N hours ────────────────────────────────────────
    sched.add_job(
        job_discovery,
        trigger=IntervalTrigger(hours=settings.SCHEDULER_DISCOVERY_HOURS),
        id="job_discovery",
        name="Auto job discovery",
        replace_existing=True,
        misfire_grace_time=600,
        max_instances=1,
    )

    # ── Job 2: Score unscored jobs every N minutes ─────────────────────────────
    sched.add_job(
        job_scoring,
        trigger=IntervalTrigger(minutes=settings.SCHEDULER_SCORE_MINUTES),
        id="job_scoring",
        name="Auto job scoring",
        replace_existing=True,
        misfire_grace_time=300,
        max_instances=1,
    )

    # ── Job 3: Archive expired approvals every N minutes ──────────────────────
    sched.add_job(
        approval_timeout_check,
        trigger=IntervalTrigger(minutes=settings.SCHEDULER_APPROVAL_TIMEOUT_MINUTES),
        id="approval_timeout",
        name="Approval timeout check",
        replace_existing=True,
        misfire_grace_time=120,
        max_instances=1,
    )

    # ── Job 4: Follow-up reminders every N minutes ────────────────────────────
    sched.add_job(
        followup_reminders,
        trigger=IntervalTrigger(minutes=settings.SCHEDULER_FOLLOWUP_MINUTES),
        id="followup_reminders",
        name="Follow-up reminders",
        replace_existing=True,
        misfire_grace_time=300,
        max_instances=1,
    )

    # ── Job 5: Daily stats at 8:00 AM IST ─────────────────────────────────────
    sched.add_job(
        daily_stats,
        trigger=CronTrigger(hour=8, minute=0, timezone="Asia/Kolkata"),
        id="daily_stats",
        name="Daily stats summary",
        replace_existing=True,
        misfire_grace_time=3600,
        max_instances=1,
    )

    sched.start()
    logger.info(
        f"[scheduler] Started — "
        f"discovery every {settings.SCHEDULER_DISCOVERY_HOURS}h, "
        f"scoring every {settings.SCHEDULER_SCORE_MINUTES}m, "
        f"timeout check every {settings.SCHEDULER_APPROVAL_TIMEOUT_MINUTES}m"
    )

    # Run initial discovery 30s after startup (gives DB time to settle)
    import asyncio
    asyncio.create_task(_delayed_initial_run())


async def stop_scheduler() -> None:
    sched = get_scheduler()
    if sched.running:
        sched.shutdown(wait=False)
        logger.info("[scheduler] Stopped")


async def _delayed_initial_run() -> None:
    """Run scoring 30s after startup to catch any unscored jobs from last run."""
    import asyncio
    await asyncio.sleep(30)
    logger.info("[scheduler] Running initial scoring pass…")
    await job_scoring()


# ── Job implementations ────────────────────────────────────────────────────────

async def job_discovery() -> None:
    """Discover new jobs from all configured sources."""
    logger.info("[scheduler:discovery] Starting scheduled job discovery…")
    start = datetime.now(timezone.utc)

    keywords = [k.strip() for k in settings.SCHEDULER_DISCOVERY_KEYWORDS.split(",") if k.strip()]
    sources  = [s.strip() for s in settings.SCHEDULER_DISCOVERY_SOURCES.split(",") if s.strip()]
    location = settings.SCHEDULER_DISCOVERY_LOCATION

    try:
        from app.core.database import AsyncSessionLocal
        from app.models.user import User
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            async with db.begin():
                # Run for all active users
                result = await db.execute(select(User).where(User.is_active == True))
                users  = result.scalars().all()

                if not users:
                    logger.info("[scheduler:discovery] No active users — skipping")
                    return

                total_saved = 0
                for user in users:
                    # Use profile-based keywords for this user
                    from app.services.automode import get_automode_config_with_profile
                    user_config   = await get_automode_config_with_profile(user, db)
                    user_keywords = user_config.get("keywords") or keywords
                    user_location = user_config.get("location") or location
                    user_sources  = user_config.get("sources")  or sources

                    logger.info(
                        f"[scheduler:discovery] User {user.id}: "
                        f"keywords={user_keywords} location={user_location}"
                    )

                    from app.agents.job_discovery import JobDiscoveryAgent
                    agent = JobDiscoveryAgent(db=db, user_id=str(user.id))
                    await agent._run_discovery({
                        "sources":        user_sources,
                        "keywords":       user_keywords,
                        "location":       user_location,
                        "max_per_source": 20,
                    })
                    total_saved += 1

                elapsed = (datetime.now(timezone.utc) - start).seconds
                logger.info(f"[scheduler:discovery] Complete — {elapsed}s elapsed")

                # Notify via Telegram
                await _notify_discovery_complete(users, keywords, location)

    except Exception as e:
        logger.error(f"[scheduler:discovery] Failed: {e}", exc_info=True)


async def job_scoring() -> None:
    """Score all unscored jobs for all users."""
    logger.info("[scheduler:scoring] Starting scheduled job scoring…")

    try:
        from app.core.database import AsyncSessionLocal
        from app.models.user import Profile, User
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            async with db.begin():
                result = await db.execute(select(User).where(User.is_active == True))
                users  = result.scalars().all()

                for user in users:
                    # Only score if user has a profile
                    profile_r = await db.execute(
                        select(Profile).where(Profile.user_id == user.id)
                    )
                    profile = profile_r.scalar_one_or_none()
                    if not profile or not profile.skills:
                        continue

                    from app.agents.job_matching import JobMatchingAgent
                    from app.agents.job_ranking  import JobRankingAgent

                    match_agent = JobMatchingAgent(db=db, user_id=str(user.id))
                    rank_agent  = JobRankingAgent(db=db,  user_id=str(user.id))

                    scored = await match_agent.score_all_pending()
                    if scored > 0:
                        await rank_agent.run()
                        logger.info(f"[scheduler:scoring] User {user.id}: scored {scored} jobs")

                        # Notify about high-match jobs
                        await _notify_high_match_jobs(user, db, scored)

                        # ── Automode: auto-draft applications for high-match jobs ──
                        from app.services.automode import is_automode_enabled, run_for_user
                        if is_automode_enabled(user):
                            logger.info(f"[scheduler:scoring] Automode ON for user {user.id} — triggering pipeline")
                            try:
                                result = await run_for_user(user, db)
                                logger.info(f"[scheduler:scoring] Automode result: {result}")
                            except Exception as ae:
                                logger.error(f"[scheduler:scoring] Automode failed: {ae}")
                        else:
                            logger.debug(f"[scheduler:scoring] Automode OFF for user {user.id}")

    except Exception as e:
        logger.error(f"[scheduler:scoring] Failed: {e}", exc_info=True)


async def approval_timeout_check() -> None:
    """Archive applications where 48h approval window has expired."""
    logger.info("[scheduler:timeout] Checking expired approvals…")

    try:
        from app.core.database import AsyncSessionLocal
        from app.models.user import Application, ApplicationStatus
        from sqlalchemy import select, and_

        cutoff  = datetime.now(timezone.utc) - timedelta(hours=48)
        warning = datetime.now(timezone.utc) - timedelta(hours=42)  # 6h warning

        async with AsyncSessionLocal() as db:
            async with db.begin():
                # Find expired approvals (past 48h)
                expired_r = await db.execute(
                    select(Application).where(
                        and_(
                            Application.status == ApplicationStatus.PENDING_APPROVAL,
                            Application.approval_notified_at <= cutoff,
                        )
                    )
                )
                expired = expired_r.scalars().all()

                for app in expired:
                    app.status = ApplicationStatus.ARCHIVED
                    app.notes  = (app.notes or "") + " [Auto-archived: 48h approval window expired]"
                    logger.info(f"[scheduler:timeout] Archived application {app.id}")

                    # Notify user
                    await _notify_archived(app, db)

                # Find approaching expiry (6h warning)
                warning_r = await db.execute(
                    select(Application).where(
                        and_(
                            Application.status == ApplicationStatus.PENDING_APPROVAL,
                            Application.approval_notified_at <= warning,
                            Application.approval_notified_at >  cutoff,
                        )
                    )
                )
                warnings = warning_r.scalars().all()

                for app in warnings:
                    await _notify_expiry_warning(app, db)

                if expired:
                    logger.info(f"[scheduler:timeout] Archived {len(expired)} expired approvals")
                if warnings:
                    logger.info(f"[scheduler:timeout] Sent {len(warnings)} expiry warnings")

    except Exception as e:
        logger.error(f"[scheduler:timeout] Failed: {e}", exc_info=True)


async def followup_reminders() -> None:
    """Send follow-up reminders for submitted applications past due date."""
    logger.info("[scheduler:followup] Checking follow-up reminders…")

    try:
        from app.core.database import AsyncSessionLocal
        from app.services.tracking_service import get_overdue_follow_ups
        from app.models.user import Application, User
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            result = await db.execute(select(User).where(User.is_active == True))
            users  = result.scalars().all()

            for user in users:
                overdue = await get_overdue_follow_ups(db=db, user_id=str(user.id))
                for item in overdue:
                    days = (datetime.now(timezone.utc) - item["submitted_at"]).days if item.get("submitted_at") else 7
                    await _notify_followup(user, item, days)

    except Exception as e:
        logger.error(f"[scheduler:followup] Failed: {e}", exc_info=True)


async def daily_stats() -> None:
    """Send daily analytics summary to all users via Telegram."""
    logger.info("[scheduler:daily_stats] Sending daily summaries…")

    try:
        from app.core.database import AsyncSessionLocal
        from app.models.user import User
        from app.services.tracking_service import get_analytics_summary
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            result = await db.execute(select(User).where(User.is_active == True))
            users  = result.scalars().all()

            for user in users:
                try:
                    analytics = await get_analytics_summary(db=db, user_id=str(user.id), days=7)
                    chat_id   = await _get_telegram_chat_id(user, db)
                    if not chat_id:
                        continue

                    status_lines = "\n".join(
                        f"  · {k.replace('_',' ')}: {v}"
                        for k, v in (analytics.get("status_breakdown") or {}).items()
                        if v > 0
                    )

                    msg = (
                        f"📊 <b>Weekly summary</b>\n\n"
                        f"🔍 Jobs discovered: <b>{analytics.get('total_jobs_discovered', 0)}</b>\n"
                        f"📝 Applications sent: <b>{analytics.get('total_applications', 0)}</b>\n"
                        f"📅 This week: <b>{analytics.get('applications_this_week', 0)}</b>\n"
                        f"📈 Response rate: <b>{round((analytics.get('response_rate', 0)) * 100)}%</b>\n"
                        f"⭐ Avg match score: <b>{analytics.get('avg_match_score', 0):.0f}%</b>\n"
                        + (f"\n<b>Pipeline:</b>\n{status_lines}" if status_lines else "")
                        + f"\n\n<i>Auto-discovery running every {settings.SCHEDULER_DISCOVERY_HOURS}h</i>"
                    )

                    from app.services.telegram import send_message
                    await send_message(chat_id=chat_id, text=msg)

                except Exception as e:
                    logger.warning(f"[scheduler:daily_stats] Failed for user {user.id}: {e}")

    except Exception as e:
        logger.error(f"[scheduler:daily_stats] Failed: {e}", exc_info=True)


# ── Scheduler status API ───────────────────────────────────────────────────────

def get_scheduler_status() -> dict:
    """Return current scheduler status for the API."""
    sched = get_scheduler()
    if not sched.running:
        return {"running": False, "jobs": []}

    jobs = []
    for job in sched.get_jobs():
        next_run = job.next_run_time
        jobs.append({
            "id":       job.id,
            "name":     job.name,
            "next_run": next_run.isoformat() if next_run else None,
            "next_run_in": _humanize(next_run) if next_run else "unknown",
        })
    return {"running": True, "jobs": jobs}


async def trigger_job_now(job_id: str) -> dict:
    """Manually trigger a scheduled job immediately."""
    job_map = {
        "job_discovery":    job_discovery,
        "job_scoring":      job_scoring,
        "approval_timeout": approval_timeout_check,
        "followup_reminders": followup_reminders,
        "daily_stats":      daily_stats,
    }
    fn = job_map.get(job_id)
    if not fn:
        return {"ok": False, "error": f"Unknown job: {job_id}"}
    import asyncio
    asyncio.create_task(fn())
    return {"ok": True, "message": f"Job '{job_id}' triggered in background"}


# ── Notification helpers ───────────────────────────────────────────────────────

async def _notify_discovery_complete(users, keywords: list, location: str) -> None:
    from app.services.telegram import send_message
    from app.core.database import AsyncSessionLocal
    from app.models.user import JobScore
    from sqlalchemy import select, func

    for user in users:
        chat_id = _get_pref(user, "telegram_chat_id")
        if not chat_id:
            continue
        try:
            async with AsyncSessionLocal() as db:
                total_r = await db.execute(
                    select(func.count()).select_from(JobScore)
                    .where(JobScore.user_id == user.id)
                )
                total = total_r.scalar_one() or 0

            await send_message(
                chat_id=chat_id,
                text=(
                    f"🔍 <b>Auto-discovery complete</b>\n\n"
                    f"Keywords: {', '.join(keywords[:4])}\n"
                    f"Location: {location}\n"
                    f"Total scored jobs: <b>{total}</b>\n\n"
                    f"<i>Next scan in {settings.SCHEDULER_DISCOVERY_HOURS} hours</i>"
                ),
            )
        except Exception as e:
            logger.debug(f"Telegram notify failed: {e}")


async def _notify_high_match_jobs(user, db, scored_count: int) -> None:
    from app.services.telegram import send_message
    from app.models.user import Job, JobScore
    from sqlalchemy import select, desc

    chat_id = _get_pref(user, "telegram_chat_id")
    if not chat_id:
        return

    try:
        high_r = await db.execute(
            select(Job, JobScore)
            .join(JobScore, JobScore.job_id == Job.id)
            .where(
                JobScore.user_id == user.id,
                JobScore.match_score >= settings.SCHEDULER_MIN_SCORE_NOTIFY,
            )
            .order_by(desc(JobScore.match_score))
            .limit(3)
        )
        high_jobs = high_r.all()

        if not high_jobs:
            return

        lines = "\n".join(
            f"  🎯 <b>{j.title}</b> @ {j.company} — {s.match_score:.0f}%"
            for j, s in high_jobs
        )
        await send_message(
            chat_id=chat_id,
            text=(
                f"✨ <b>{len(high_jobs)} high-match jobs</b> found "
                f"(scored {scored_count} new jobs)\n\n"
                + lines
                + f"\n\n<a href='{settings.APP_BASE_URL}/jobs'>View all jobs →</a>"
            ),
        )
    except Exception as e:
        logger.debug(f"High-match notify failed: {e}")


async def _notify_archived(app, db) -> None:
    from app.models.user import Job, User
    from app.services.telegram import send_message

    try:
        user = await db.get(User, app.user_id)
        job  = await db.get(Job,  app.job_id) if app.job_id else None
        chat_id = _get_pref(user, "telegram_chat_id") if user else None
        if not chat_id:
            return
        await send_message(
            chat_id=chat_id,
            text=(
                f"🗃 <b>Application auto-archived</b>\n\n"
                f"<b>{job.title if job else 'Application'}</b>"
                + (f" @ {job.company}" if job else "")
                + "\n\n48-hour approval window expired without a decision.\n"
                f"The application has been archived. You can re-start it from the web app."
            ),
        )
    except Exception as e:
        logger.debug(f"Archive notify failed: {e}")


async def _notify_expiry_warning(app, db) -> None:
    from app.models.user import Job, User
    from app.services.telegram import send_message, notify_approval_timeout_warning

    try:
        user = await db.get(User, app.user_id)
        job  = await db.get(Job,  app.job_id) if app.job_id else None
        chat_id = _get_pref(user, "telegram_chat_id") if user else None
        if not chat_id:
            return
        await notify_approval_timeout_warning(
            chat_id=chat_id,
            application={"id": str(app.id), "email_subject": app.email_subject or ""},
            job={"title": job.title if job else "", "company": job.company if job else ""},
        )
    except Exception as e:
        logger.debug(f"Warning notify failed: {e}")


async def _notify_followup(user, item: dict, days: int) -> None:
    from app.services.telegram import notify_follow_up

    chat_id = _get_pref(user, "telegram_chat_id")
    if not chat_id:
        return
    try:
        await notify_follow_up(
            chat_id=chat_id,
            job=item.get("job", {}),
            days=days,
        )
    except Exception as e:
        logger.debug(f"Follow-up notify failed: {e}")


async def _get_telegram_chat_id(user, db) -> str | None:
    return _get_pref(user, "telegram_chat_id")


def _get_pref(user, key: str) -> str | None:
    if not user:
        return None
    prefs = user.preferences or {}
    return prefs.get(key)


def _humanize(dt: datetime) -> str:
    if not dt:
        return "unknown"
    diff = dt - datetime.now(timezone.utc)
    secs = int(diff.total_seconds())
    if secs < 60:
        return f"{secs}s"
    if secs < 3600:
        return f"{secs//60}m"
    if secs < 86400:
        return f"{secs//3600}h {(secs%3600)//60}m"
    return f"{secs//86400}d {(secs%86400)//3600}h"