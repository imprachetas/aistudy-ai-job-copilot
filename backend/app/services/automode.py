"""
Sprint 1C — Automode Engine

Concept:
  When automode is ON for a user, the scheduler triggers this engine after
  every discovery+scoring cycle. It checks which newly-scored jobs meet
  the user's threshold, runs the full application pipeline for each one
  (Agents 7→8→10→11), and sends Telegram approval notifications.

  The human ONLY touches Telegram — tap ✅ Approve or ❌ Reject.
  Everything else is autonomous.

Flow:
  scheduler.job_discovery()
    └→ scheduler.job_scoring()
          └→ automode.run_for_user(user)        ← this file
                └→ filter high-match jobs
                └→ check daily limit
                └→ for each job:
                      Agent 7: customise_resume()
                      Agent 8: cover_letter()
                      Agent 10: email_draft()
                      Agent 11: send_telegram_approval()

Settings stored in user.preferences["automode"]:
  {
    "enabled":   true,
    "threshold": 75,          # min match score to auto-draft
    "limit":     5,           # max applications per day
    "location":  "Bangalore",
    "keywords":  ["Java", "Spring Boot"],
    "sources":   ["naukri", "linkedin"]
  }
"""

import logging
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)


# ── Default automode config ────────────────────────────────────────────────────

DEFAULT_CONFIG = {
    "enabled":   False,
    "threshold": 75,
    "limit":     5,
    "location":  "Bangalore",
    "keywords":  ["Java", "Spring Boot", "Microservices"],
    "sources":   ["naukri", "linkedin", "indeed", "wellfound"],
    # Pipeline step toggles
    "customise_resume":    True,
    "cover_letter":        True,
    "recruiter_outreach":  False,
    "draft_email":         True,
}


def get_automode_config(user) -> dict:
    """Get user's automode config, merged with defaults."""
    prefs = user.preferences or {}
    saved = prefs.get("automode", {})
    return {**DEFAULT_CONFIG, **saved}


async def get_automode_config_with_profile(user, db) -> dict:
    """
    Get automode config enriched with user profile data.
    If keywords not manually set, extract top skills from profile.
    If location not set, try to infer from profile experience.
    """
    config = get_automode_config(user)

    # Only auto-populate if user hasn't manually set keywords
    if config.get("keywords") == DEFAULT_CONFIG["keywords"]:
        try:
            from sqlalchemy import select
            from app.models.user import Profile

            result = await db.execute(
                select(Profile).where(Profile.user_id == user.id)
            )
            profile = result.scalar_one_or_none()

            if profile and profile.skills:
                # Extract top skill names sorted by confidence/years
                skills = profile.skills or []
                # Sort by confidence desc, then years desc
                sorted_skills = sorted(
                    skills,
                    key=lambda s: (
                        s.get("confidence", 0) if isinstance(s, dict) else 0,
                        s.get("years", 0) if isinstance(s, dict) else 0,
                    ),
                    reverse=True,
                )
                # Take top 6 skills as keywords
                keywords = []
                for s in sorted_skills[:6]:
                    name = s.get("name", s) if isinstance(s, dict) else str(s)
                    if name and len(name) > 1:
                        keywords.append(name)

                if keywords:
                    config["keywords"] = keywords
                    import logging
                    logging.getLogger(__name__).info(
                        f"[automode] Profile-derived keywords: {keywords}"
                    )

            # Also get domains for better search
            if profile and profile.domains:
                config["domains"] = profile.domains

            # Get seniority for filtering
            if profile and profile.seniority_level:
                config["seniority"] = profile.seniority_level

        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"[automode] Profile read failed: {e}")

    return config


def is_automode_enabled(user) -> bool:
    return get_automode_config(user).get("enabled", False)


# ── Main automode runner ───────────────────────────────────────────────────────

async def run_for_user(user, db) -> dict:
    """
    Run the full automode pipeline for one user via LangGraph.

    Concept: Previously this called agents directly in sequence.
    Now it delegates to the LangGraph state machine which:
    - Runs discovery, scoring, ranking as a proper graph
    - Checkpoints state after each node
    - Routes jobs conditionally (high match → apply, low → skip)
    - Handles errors without stopping the whole pipeline

    Returns a summary dict with what was done.
    """
    # Get config enriched with profile skills as keywords
    config    = await get_automode_config_with_profile(user, db)
    user_id   = str(user.id)
    threshold = config["threshold"]
    limit     = config["limit"]

    logger.info(
        f"[automode] Starting LangGraph pipeline for user {user_id} "
        f"threshold={threshold}% limit={limit}/day "
        f"keywords={config.get('keywords', [])}"
    )

    # Check daily limit before starting the graph
    daily_count = await _get_daily_application_count(user_id, db)
    if daily_count >= limit:
        logger.info(f"[automode] Daily limit reached ({limit}/day) for user {user_id}")
        return {"skipped": True, "reason": "daily_limit_reached", "limit": limit}

    # Delegate to LangGraph pipeline
    # The graph handles: discover → score → rank → filter → apply → notify
    try:
        from app.workflows.job_pipeline import run_pipeline
        summary = await run_pipeline(
            user_id     = user_id,
            keywords    = config.get("keywords", ["Java", "Spring Boot"]),
            location    = config.get("location", "Bangalore"),
            sources     = config.get("sources",  ["naukri", "linkedin"]),
            threshold   = float(threshold),
            daily_limit = int(limit),
            daily_count = int(daily_count),
            db          = db,
        )
        logger.info(f"[automode] LangGraph pipeline complete: {summary}")
        return summary

    except Exception as e:
        logger.error(f"[automode] LangGraph pipeline failed: {e}", exc_info=True)
        # Graceful fallback — report error but don't crash the scheduler
        return {"error": str(e), "user_id": user_id}


async def _process_job(user, job, score: float, config: dict, db) -> dict:
    """
    Run the full application pipeline for a single job.

    Concept: This is the sequential agent chain —
    Agent 7 → Agent 8 → Agent 10 → Agent 11
    Each agent's output feeds the next.
    """
    user_id = str(user.id)
    job_id  = str(job.id)

    logger.info(
        f"[automode] Processing: {job.title} @ {job.company} "
        f"(score={score:.0f}%) for user {user_id}"
    )

    try:
        # ── Agent 7: Resume Customisation ─────────────────────────────────────
        logger.info(f"[automode] Agent 7: Customising resume for {job.title}")
        from app.agents.resume_customisation import ResumeCustomisationAgent
        resume_agent = ResumeCustomisationAgent(db=db, user_id=user_id)
        resume = await resume_agent.run(job_id=job_id)
        logger.info(f"[automode] Agent 7 done: resume v{resume.version}")

        # ── Agent 8: Cover Letter ──────────────────────────────────────────────
        logger.info(f"[automode] Agent 8: Generating cover letter")
        from app.agents.cover_letter import CoverLetterAgent
        cl_agent = CoverLetterAgent(db=db, user_id=user_id)
        cover_letter = await cl_agent.run(job_id=job_id, tone="professional")
        logger.info(f"[automode] Agent 8 done: cover letter {cover_letter.id}")

        # ── Agent 10: Email Draft ──────────────────────────────────────────────
        logger.info(f"[automode] Agent 10: Drafting application email")
        from app.agents.email_drafting import EmailDraftingAgent
        email_agent = EmailDraftingAgent(db=db, user_id=user_id)
        application = await email_agent.run(job_id=job_id)
        logger.info(f"[automode] Agent 10 done: application {application.id}")

        # ── Agent 11: Approval Gate — send Telegram notification ───────────────
        # This is the ONLY human touchpoint in the entire pipeline
        chat_id = _get_pref(user, "telegram_chat_id")
        if chat_id:
            logger.info(f"[automode] Agent 11: Sending Telegram approval request")
            from app.services.telegram import notify_approval_ready
            await notify_approval_ready(
                chat_id=chat_id,
                application={
                    "id":            str(application.id),
                    "email_subject": application.email_subject or f"Application for {job.title}",
                },
                job={
                    "title":    job.title,
                    "company":  job.company,
                    "location": job.location or "",
                    "score":    score,
                },
            )

            # Update application status to pending_approval
            from app.models.user import ApplicationStatus
            application.status              = ApplicationStatus.PENDING_APPROVAL
            application.approval_notified_at = datetime.now(timezone.utc)
            logger.info(f"[automode] Agent 11 done: approval notification sent")
        else:
            logger.warning(
                f"[automode] No telegram_chat_id for user {user_id} — "
                f"application {application.id} drafted but not notified"
            )

        await db.flush()

        return {
            "ok":             True,
            "job_id":         job_id,
            "job_title":      job.title,
            "company":        job.company,
            "score":          score,
            "application_id": str(application.id),
            "notified":       bool(chat_id),
        }

    except Exception as e:
        logger.error(
            f"[automode] Failed processing {job.title} @ {job.company}: "
            f"{type(e).__name__}: {e}",
            exc_info=True,
        )
        return {
            "ok":       False,
            "job_id":   job_id,
            "job_title": job.title,
            "error":    str(e),
        }


# ── Database helpers ───────────────────────────────────────────────────────────

async def _find_qualifying_jobs(user_id: str, threshold: float, db) -> list:
    """
    Find jobs that:
    1. Score >= threshold
    2. No existing application (not already applied or drafted)
    3. Discovered in the last 24 hours (fresh jobs only)

    Concept: We join JobScore with Job, filter by score threshold,
    then LEFT JOIN with Application to exclude already-processed jobs.
    """
    from sqlalchemy import select, and_, not_, exists
    from app.models.user import Application, Job, JobScore

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    # Find high-scoring jobs
    scores_r = await db.execute(
        select(Job, JobScore.match_score)
        .join(JobScore, JobScore.job_id == Job.id)
        .where(
            and_(
                JobScore.user_id    == user_id,
                JobScore.match_score >= threshold,
                Job.crawled_at      >= cutoff,
                Job.is_active       == True,
                # Exclude jobs that already have an application
                not_(
                    exists(
                        select(Application.id).where(
                            and_(
                                Application.user_id == user_id,
                                Application.job_id  == Job.id,
                            )
                        )
                    )
                ),
            )
        )
        .order_by(JobScore.match_score.desc())
        .limit(20)
    )
    return scores_r.all()


async def _get_daily_application_count(user_id: str, db) -> int:
    """Count applications drafted today to enforce daily limit."""
    from sqlalchemy import select, func, and_
    from app.models.user import Application, ApplicationStatus

    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    result = await db.execute(
        select(func.count()).select_from(Application).where(
            and_(
                Application.user_id   == user_id,
                Application.created_at >= today_start,
                Application.status.in_([
                    ApplicationStatus.PENDING_APPROVAL,
                    ApplicationStatus.APPROVED,
                    ApplicationStatus.SUBMITTED,
                ]),
            )
        )
    )
    return result.scalar_one() or 0


def _get_pref(user, key: str) -> str | None:
    prefs = user.preferences or {}
    return prefs.get(key)


# ── Config management ──────────────────────────────────────────────────────────

async def update_automode_config(user, db, **kwargs) -> dict:
    """
    Update user's automode settings.
    Called when user sends /automode or /config commands on Telegram.
    """
    prefs  = user.preferences or {}
    config = prefs.get("automode", {**DEFAULT_CONFIG})

    allowed = {"enabled", "threshold", "limit", "location", "keywords", "sources"}
    for key, val in kwargs.items():
        if key in allowed:
            config[key] = val

    user.preferences = {**prefs, "automode": config}
    await db.flush()
    return config


async def set_telegram_chat_id(user, db, chat_id: str) -> None:
    """Link a Telegram chat_id to the user account."""
    prefs = user.preferences or {}
    user.preferences = {**prefs, "telegram_chat_id": chat_id}
    await db.flush()
    logger.info(f"[automode] Linked chat_id {chat_id} to user {user.id}")