"""
Routes for:
  Agent 7  — Resume Customisation Agent
  Agent 8  — Cover Letter Agent
  Agent 9  — Recruiter Outreach Agent
  Agent 10 — Email Drafting Agent
  Agent 11 — Approval Gate Agent
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser
from app.schemas.auth import (
    ApplicationApproveRequest, ApplicationRejectRequest,
    ApplicationResponse, CoverLetterGenerateRequest,
    CoverLetterRegenerateRequest, CoverLetterResponse,
    OKResponse, OutreachResponse, ResumeResponse,
)
from app.services.audit import log_action

router = APIRouter(prefix="/applications", tags=["agents-7-11: application materials"])


# ── Static routes FIRST (must come before /{variable} routes) ─────────────────

@router.post("/cover-letter/generate", response_model=CoverLetterResponse,
             status_code=status.HTTP_201_CREATED, summary="Agent 8 — Generate cover letter")
async def generate_cover_letter(
    body: CoverLetterGenerateRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.cover_letter import CoverLetterAgent
    agent = CoverLetterAgent(db=db, user_id=str(current_user.id))
    cl = await agent.run(job_id=body.job_id, tone=body.tone, custom_notes=body.custom_notes)
    await log_action(db, user_id=str(current_user.id), action="cover_letter.generate",
                     resource_type="cover_letter", resource_id=str(cl.id))
    return cl


@router.post("/cover-letter/{cover_letter_id}/regenerate", response_model=CoverLetterResponse,
             summary="Agent 8 — Regenerate cover letter with feedback")
async def regenerate_cover_letter(
    cover_letter_id: str,
    body: CoverLetterRegenerateRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.cover_letter import CoverLetterAgent
    from app.models.user import CoverLetter
    existing = await db.get(CoverLetter, cover_letter_id)
    if not existing or str(existing.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Cover letter not found")
    agent = CoverLetterAgent(db=db, user_id=str(current_user.id))
    return await agent.regenerate(existing=existing, feedback=body.feedback, tone=body.tone)


@router.get("/pending-approval", summary="List applications awaiting approval")
async def list_pending_approvals(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.user import Application, ApplicationStatus
    result = await db.execute(
        select(Application).where(
            Application.user_id == current_user.id,
            Application.status == ApplicationStatus.PENDING_APPROVAL,
        ).order_by(Application.approval_notified_at.desc())
    )
    apps = result.scalars().all()
    return [
        {
            "id": str(a.id), "job_id": str(a.job_id) if a.job_id else None,
            "status": a.status.value, "email_subject": a.email_subject,
            "email_draft": a.email_draft, "recruiter_email": a.recruiter_email,
            "approval_notified_at": a.approval_notified_at,
            "created_at": a.created_at,
        }
        for a in apps
    ]


# ── Dynamic routes (with path parameters) ─────────────────────────────────────

@router.post("/{job_id}/resume/customise", response_model=ResumeResponse,
             summary="Agent 7 — Customise resume for a specific job")
async def customise_resume(
    job_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.resume_customisation import ResumeCustomisationAgent
    agent = ResumeCustomisationAgent(db=db, user_id=str(current_user.id))
    resume = await agent.run(job_id=job_id)
    await log_action(db, user_id=str(current_user.id), action="resume.customise",
                     resource_type="resume", resource_id=str(resume.id),
                     extra={"job_id": job_id})
    return resume


@router.post("/{job_id}/outreach", response_model=OutreachResponse,
             status_code=status.HTTP_201_CREATED, summary="Agent 9 — Draft recruiter outreach")
async def generate_outreach(
    job_id: str,
    body: dict,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.recruiter_outreach import RecruiterOutreachAgent
    agent = RecruiterOutreachAgent(db=db, user_id=str(current_user.id))
    msg = await agent.run(
        job_id=job_id,
        channel=body.get("channel", "email"),
        recruiter_name=body.get("recruiter_name"),
        recruiter_email=body.get("recruiter_email"),
    )
    await log_action(db, user_id=str(current_user.id), action="outreach.generate",
                     resource_type="outreach_msg", resource_id=str(msg.id))
    return msg


@router.post("/{job_id}/email/draft", response_model=ApplicationResponse,
             status_code=status.HTTP_201_CREATED, summary="Agent 10 — Draft application email")
async def draft_application_email(
    job_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.email_drafting import EmailDraftingAgent
    agent = EmailDraftingAgent(db=db, user_id=str(current_user.id))
    application = await agent.run(job_id=job_id)
    await log_action(db, user_id=str(current_user.id), action="email.draft",
                     resource_type="application", resource_id=str(application.id))
    return application


@router.get("/{application_id}/email/preview", summary="Preview drafted email")
async def preview_email(
    application_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.models.user import Application
    app = await db.get(Application, application_id)
    if not app or str(app.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Application not found")
    return {
        "subject": app.email_subject,
        "body": app.email_draft,
        "recruiter_email": app.recruiter_email,
        "status": app.status.value if app.status else None,
    }


@router.post("/{application_id}/request-approval", response_model=OKResponse,
             summary="Agent 11 — Send approval notification")
async def request_approval(
    application_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.approval_gate import ApprovalGateAgent
    agent = ApprovalGateAgent(db=db, user_id=str(current_user.id))
    await agent.request_approval(application_id=application_id)
    await log_action(db, user_id=str(current_user.id), action="application.approval_requested",
                     resource_type="application", resource_id=application_id)
    return OKResponse(message="Approval notification sent.")


@router.post("/{application_id}/approve", response_model=OKResponse, summary="Agent 11 — Approve application")
async def approve_application(
    application_id: str,
    body: ApplicationApproveRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.approval_gate import ApprovalGateAgent
    agent = ApprovalGateAgent(db=db, user_id=str(current_user.id))
    await agent.approve(application_id=application_id, edits=body.edits)
    await log_action(db, user_id=str(current_user.id), action="application.approved",
                     resource_type="application", resource_id=application_id)
    return OKResponse(message="Application approved and submitting now.")


@router.post("/{application_id}/reject", response_model=OKResponse, summary="Agent 11 — Reject application")
async def reject_application(
    application_id: str,
    body: ApplicationRejectRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.approval_gate import ApprovalGateAgent
    agent = ApprovalGateAgent(db=db, user_id=str(current_user.id))
    await agent.reject(application_id=application_id, reason=body.reason, learn=body.learn)
    await log_action(db, user_id=str(current_user.id), action="application.rejected",
                     resource_type="application", resource_id=application_id,
                     extra={"reason": body.reason})
    return OKResponse(message="Application rejected and archived.")
