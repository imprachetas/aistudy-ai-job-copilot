"""
Routes for:
  Agent 12 — Application Submission Agent
  Agent 13 — Interview Preparation Agent
  Agent 14 — Salary Negotiation Agent
  Agent 15 — Application Tracking Agent
  Agent 16 — Learning & Feedback Agent
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser
from app.schemas.auth import (
    AnalyticsSummaryResponse, ApplicationResponse,
    ApplicationStatusUpdateRequest, FeedbackRequest,
    InterviewPrepResponse, OKResponse, SalaryNegotiationResponse,
)
from app.services.audit import log_action

router = APIRouter(prefix="/pipeline", tags=["agents-12-16: submission, tracking & learning"])


# ── Static routes first ───────────────────────────────────────────────────────

@router.get("/tracker", summary="Agent 15 — Kanban board of all applications")
async def get_tracker(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.services.tracking_service import get_kanban_board
    return await get_kanban_board(db=db, user_id=str(current_user.id))


@router.get("/tracker/follow-ups", summary="Agent 15 — List overdue follow-ups")
async def get_follow_ups(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.services.tracking_service import get_overdue_follow_ups
    return await get_overdue_follow_ups(db=db, user_id=str(current_user.id))


@router.get("/analytics", response_model=AnalyticsSummaryResponse, summary="Analytics summary")
async def get_analytics(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=30, ge=7, le=365),
):
    from app.services.tracking_service import get_analytics_summary
    return await get_analytics_summary(db=db, user_id=str(current_user.id), days=days)


@router.post("/feedback", response_model=OKResponse, summary="Agent 16 — Submit feedback")
async def submit_feedback(
    body: FeedbackRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.learning_feedback import LearningFeedbackAgent
    from app.models.user import Feedback

    feedback_record = Feedback(
        user_id=current_user.id,
        application_id=body.application_id,
        job_id=body.job_id,
        action=body.action,
        reason=body.reason,
        learn=body.learn,
    )
    db.add(feedback_record)
    await db.flush()

    if body.learn:
        agent = LearningFeedbackAgent(db=db, user_id=str(current_user.id))
        await agent.process(feedback_id=str(feedback_record.id))

    await log_action(db, user_id=str(current_user.id), action=f"feedback.{body.action}",
                     resource_type="feedback", resource_id=str(feedback_record.id))
    return OKResponse(message="Feedback recorded.")


@router.get("/feedback/summary", summary="Agent 16 — Learning model summary")
async def get_learning_summary(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.learning_feedback import LearningFeedbackAgent
    agent   = LearningFeedbackAgent(db=db, user_id=str(current_user.id))
    summary = await agent.get_summary()

    # Merge in saved learning config preferences
    prefs        = current_user.preferences or {}
    learning_cfg = prefs.get("learning", {})
    summary.update({
        "weight_overrides":  learning_cfg.get("weight_overrides",  {}),
        "tone_preference":   learning_cfg.get("tone_preference",   summary.get("tone_preference", "professional")),
        "min_salary_lpa":    learning_cfg.get("min_salary_lpa",    None),
        "max_job_age_days":  learning_cfg.get("max_job_age_days",  None),
        "exclude_keywords":  learning_cfg.get("exclude_keywords",  []),
        "prefer_keywords":   learning_cfg.get("prefer_keywords",   []),
    })
    return summary


@router.delete("/feedback/reset", response_model=OKResponse, summary="Agent 16 — Reset learning")
async def reset_learning(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.learning_feedback import LearningFeedbackAgent
    agent = LearningFeedbackAgent(db=db, user_id=str(current_user.id))
    await agent.reset(user_id=str(current_user.id))
    await log_action(db, user_id=str(current_user.id), action="learning.reset")
    return OKResponse(message="Learning model reset to defaults.")


# ── Dynamic routes ────────────────────────────────────────────────────────────

@router.post("/submit/{application_id}", response_model=OKResponse,
             summary="Agent 12 — Submit an approved application")
async def submit_application(
    application_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.application_submission import ApplicationSubmissionAgent
    from app.models.user import Application, ApplicationStatus

    app = await db.get(Application, application_id)
    if not app or str(app.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Application not found")
    if app.status != ApplicationStatus.APPROVED:
        raise HTTPException(
            status_code=403,
            detail=f"Cannot submit — status is '{app.status.value}'. Must be 'approved'.",
        )

    agent = ApplicationSubmissionAgent(db=db, user_id=str(current_user.id))
    confirmation = await agent.run(application_id=application_id)
    await log_action(db, user_id=str(current_user.id), action="application.submitted",
                     resource_type="application", resource_id=application_id,
                     extra={"confirmation": confirmation})
    return OKResponse(message=f"Application submitted. Confirmation: {confirmation}")


@router.get("/interview-prep/{application_id}", response_model=InterviewPrepResponse,
            summary="Agent 13 — Generate interview prep pack")
async def get_interview_prep(
    application_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.interview_prep import InterviewPrepAgent
    from app.models.user import Application

    app = await db.get(Application, application_id)
    if not app or str(app.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Application not found")

    agent = InterviewPrepAgent(db=db, user_id=str(current_user.id))
    return await agent.run(application_id=application_id)


@router.post("/interview-prep/{application_id}/refresh", response_model=InterviewPrepResponse,
             summary="Agent 13 — Refresh interview prep")
async def refresh_interview_prep(
    application_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.interview_prep import InterviewPrepAgent
    agent = InterviewPrepAgent(db=db, user_id=str(current_user.id))
    return await agent.run(application_id=application_id, force_refresh=True)


@router.get("/salary/{application_id}", response_model=SalaryNegotiationResponse,
            summary="Agent 14 — Salary negotiation intelligence")
async def get_salary_negotiation(
    application_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.salary_negotiation import SalaryNegotiationAgent
    agent = SalaryNegotiationAgent(db=db, user_id=str(current_user.id))
    return await agent.run(application_id=application_id)


@router.patch("/tracker/{application_id}/status", response_model=ApplicationResponse,
              summary="Agent 15 — Update application status")
async def update_application_status(
    application_id: str,
    body: ApplicationStatusUpdateRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.application_tracking import ApplicationTrackingAgent
    agent = ApplicationTrackingAgent(db=db, user_id=str(current_user.id))
    updated = await agent.update_status(
        application_id=application_id,
        new_status=body.status,
        notes=body.notes,
        interview_date=body.interview_date,
        offer_amount=body.offer_amount,
    )
    await log_action(db, user_id=str(current_user.id),
                     action=f"application.status.{body.status}",
                     resource_type="application", resource_id=application_id)
    return updated


@router.patch("/learning-config", summary="Agent 16 — Save learning preferences and weight overrides")
async def save_learning_config(
    body: dict,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """
    Save user learning preferences:
    - weight_overrides: manual scoring weight overrides
    - tone_preference: cover letter tone
    - min_salary_lpa: minimum salary filter
    - max_job_age_days: only show recent jobs
    - exclude_keywords: hide jobs with these keywords
    - prefer_keywords: boost score for these keywords
    """
    prefs        = current_user.preferences or {}
    learning_cfg = prefs.get("learning", {})

    allowed = {
        "weight_overrides", "tone_preference", "min_salary_lpa",
        "max_job_age_days", "exclude_keywords", "prefer_keywords",
    }
    for key, val in body.items():
        if key in allowed:
            learning_cfg[key] = val

    current_user.preferences = {**prefs, "learning": learning_cfg}

    import logging
    logging.getLogger(__name__).info(
        f"[learning-config] Saved for user {current_user.id}: {list(learning_cfg.keys())}"
    )

    return {"ok": True, "saved": list(learning_cfg.keys()), "config": learning_cfg}


@router.get("/learning-config", summary="Agent 16 — Get current learning configuration")
async def get_learning_config(
    current_user: CurrentUser,
):
    prefs = current_user.preferences or {}
    return prefs.get("learning", {
        "weight_overrides":  {},
        "tone_preference":   "professional",
        "min_salary_lpa":    None,
        "max_job_age_days":  None,
        "exclude_keywords":  [],
        "prefer_keywords":   [],
    })