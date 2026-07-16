"""Application tracking queries — Kanban grouping, analytics, follow-ups."""

from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Application, ApplicationStatus, Job, JobScore


async def get_kanban_board(db: AsyncSession, user_id: str) -> dict:
    """Return applications grouped by status for the Kanban view."""
    result = await db.execute(
        select(Application, Job)
        .outerjoin(Job, Job.id == Application.job_id)
        .where(Application.user_id == user_id)
        .order_by(Application.updated_at.desc())
    )
    rows = result.all()

    board: dict[str, list] = {}
    for app, job in rows:
        status = app.status.value if app.status else "discovered"
        if status not in board:
            board[status] = []
        board[status].append({
            "id":                  str(app.id),
            "status":              status,
            "job_id":              str(app.job_id) if app.job_id else None,
            "job":                 {"title": job.title, "company": job.company} if job else None,
            "email_subject":       app.email_subject,
            "recruiter_email":     app.recruiter_email,
            "approved_at":         app.approved_at,
            "submitted_at":        app.submitted_at,
            "interview_date":      app.interview_date,
            "offer_amount":        app.offer_amount,
            "follow_up_due_at":    app.follow_up_due_at,
            "notes":               app.notes,
            "created_at":          app.created_at,
            "updated_at":          app.updated_at,
        })
    return board


async def get_overdue_follow_ups(db: AsyncSession, user_id: str) -> list[dict]:
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(Application, Job)
        .outerjoin(Job, Job.id == Application.job_id)
        .where(
            and_(
                Application.user_id == user_id,
                Application.follow_up_due_at <= now,
                Application.status == ApplicationStatus.SUBMITTED,
            )
        )
        .order_by(Application.follow_up_due_at)
    )
    return [
        {
            "id":              str(a.id),
            "job":             {"title": j.title, "company": j.company} if j else None,
            "submitted_at":    a.submitted_at,
            "follow_up_due_at": a.follow_up_due_at,
        }
        for a, j in result.all()
    ]


async def get_analytics_summary(db: AsyncSession, user_id: str, days: int = 30) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)

    # Total jobs discovered
    total_jobs = (await db.execute(
        select(func.count()).select_from(JobScore).where(JobScore.user_id == user_id)
    )).scalar_one() or 0

    # All applications
    all_apps = (await db.execute(
        select(Application).where(Application.user_id == user_id)
    )).scalars().all()

    total_apps = len(all_apps)
    this_week = sum(
        1 for a in all_apps
        if a.created_at and a.created_at >= datetime.now(timezone.utc) - timedelta(days=7)
    )

    # Response rate = (screening + interview + offer + accepted) / submitted
    submitted = sum(1 for a in all_apps if a.status in (
        ApplicationStatus.SUBMITTED, ApplicationStatus.ACKNOWLEDGED,
        ApplicationStatus.SCREENING, ApplicationStatus.INTERVIEW_SCHEDULED,
        ApplicationStatus.OFFER_RECEIVED, ApplicationStatus.ACCEPTED,
    ))
    responded = sum(1 for a in all_apps if a.status in (
        ApplicationStatus.SCREENING, ApplicationStatus.INTERVIEW_SCHEDULED,
        ApplicationStatus.OFFER_RECEIVED, ApplicationStatus.ACCEPTED,
    ))
    response_rate = round(responded / submitted, 3) if submitted > 0 else 0.0

    # Average match score
    avg_score_row = (await db.execute(
        select(func.avg(JobScore.match_score)).where(JobScore.user_id == user_id)
    )).scalar_one()
    avg_score = round(float(avg_score_row or 0), 1)

    # Status breakdown
    status_breakdown: dict[str, int] = {}
    for a in all_apps:
        key = a.status.value if a.status else "unknown"
        status_breakdown[key] = status_breakdown.get(key, 0) + 1

    return {
        "total_jobs_discovered":   total_jobs,
        "total_applications":      total_apps,
        "applications_this_week":  this_week,
        "response_rate":           response_rate,
        "avg_match_score":         avg_score,
        "top_source":              None,
        "status_breakdown":        status_breakdown,
    }
