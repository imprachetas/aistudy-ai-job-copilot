"""Agent 1 — Resume Intelligence  |  Agent 2 — LinkedIn Intelligence"""

import logging
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.services.audit import log_action

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ingestion", tags=["agent-1-2: ingestion"])

ALLOWED_EXTENSIONS = {"pdf", "docx"}


# ── Agent 1: Resume Upload ────────────────────────────────────────────────────
# NOTE: When a route has UploadFile, use Depends(get_current_user) directly
# instead of the CurrentUser type alias — they are equivalent but the alias
# causes FastAPI's Annotated+Depends conflict when mixed with File params.

@router.post("/resume/upload", summary="Agent 1 — Parse resume (PDF or DOCX)")
async def upload_resume(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    filename = file.filename or "resume"
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported file type '.{ext}'. Please upload a PDF or DOCX file.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="Uploaded file is empty")

    logger.info(f"Resume upload: {filename} ({len(content)} bytes) user={current_user.id}")

    from app.agents.resume_intelligence import ResumeIntelligenceAgent
    agent = ResumeIntelligenceAgent(db=db, user_id=str(current_user.id))
    profile = await agent.run(file_bytes=content, filename=filename)

    await log_action(db, user_id=str(current_user.id), action="resume.upload",
                     resource_type="profile", resource_id=str(profile.id))

    return {
        "id":               str(profile.id),
        "user_id":          str(profile.user_id),
        "seniority_level":  profile.seniority_level,
        "total_years_exp":  profile.total_years_exp,
        "domains":          profile.domains or [],
        "skills_count":     len(profile.skills or []),
        "experience_count": len(profile.experience or []),
        "message":          "Resume parsed successfully",
    }


@router.get("/resume/versions", summary="List all versioned resumes")
async def list_resume_versions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.user import Resume
    result = await db.execute(
        select(Resume)
        .where(Resume.user_id == current_user.id)
        .order_by(Resume.created_at.desc())
    )
    return [
        {
            "id":                  str(r.id),
            "version":             r.version,
            "label":               r.label,
            "created_for_job_id":  str(r.created_for_job_id) if r.created_for_job_id else None,
            "keyword_changes":     r.keyword_changes or [],
            "created_at":          r.created_at,
        }
        for r in result.scalars().all()
    ]


@router.get("/resume/{resume_id}/download", summary="Download decrypted resume text")
async def download_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.user import Resume
    from app.services.encryption import decrypt_text
    from fastapi.responses import PlainTextResponse

    resume = await db.get(Resume, resume_id)
    if not resume or str(resume.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Resume not found")
    if not resume.content_encrypted:
        raise HTTPException(status_code=404, detail="No content stored")
    return PlainTextResponse(content=decrypt_text(resume.content_encrypted))


# ── Agent 2: LinkedIn ──────────────────────────────────────────────────────────

@router.post("/linkedin/url", summary="Agent 2 — Scrape LinkedIn profile by URL")
async def scrape_linkedin(
    body: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    linkedin_url: str = body.get("linkedin_url", "").strip()
    if not linkedin_url:
        raise HTTPException(status_code=422, detail="linkedin_url is required")

    from app.agents.linkedin_intelligence import LinkedInIntelligenceAgent
    agent = LinkedInIntelligenceAgent(db=db, user_id=str(current_user.id))
    profile = await agent.run(linkedin_url=linkedin_url)
    await log_action(db, user_id=str(current_user.id), action="linkedin.scrape",
                     resource_type="profile", resource_id=str(profile.id))
    return {
        "id":           str(profile.id),
        "linkedin_url": profile.linkedin_url,
        "skills_count": len(profile.skills or []),
        "message":      "LinkedIn profile imported",
    }


@router.post("/linkedin/manual", summary="Agent 2 — Import LinkedIn data export ZIP/JSON")
async def ingest_linkedin_export(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    content = await file.read()
    from app.agents.linkedin_intelligence import LinkedInIntelligenceAgent
    agent = LinkedInIntelligenceAgent(db=db, user_id=str(current_user.id))
    profile = await agent.run_from_export(
        export_bytes=content, filename=file.filename or "export.zip"
    )
    return {
        "id":           str(profile.id),
        "skills_count": len(profile.skills or []),
        "message":      "LinkedIn export imported",
    }


# ── Resume view & download ─────────────────────────────────────────────────────

@router.get("/resume/{resume_id}/view", summary="View resume as plain text in browser")
async def view_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.user import Resume
    from app.services.encryption import decrypt_text
    from fastapi.responses import PlainTextResponse

    resume = await db.get(Resume, resume_id)
    if not resume or str(resume.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Resume not found")
    if not resume.content_encrypted:
        raise HTTPException(status_code=404, detail="No content stored")

    content = decrypt_text(resume.content_encrypted)
    return PlainTextResponse(
        content=content,
        media_type="text/plain",
        headers={"Content-Disposition": f"inline; filename=\"resume_v{resume.version}.txt\""},
    )


@router.get("/resume/{resume_id}/download/txt", summary="Download resume as .txt file")
async def download_resume_txt(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.user import Resume
    from app.services.encryption import decrypt_text
    from fastapi.responses import Response

    resume = await db.get(Resume, resume_id)
    if not resume or str(resume.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Resume not found")
    if not resume.content_encrypted:
        raise HTTPException(status_code=404, detail="No content stored")

    content = decrypt_text(resume.content_encrypted)
    label   = (resume.label or f"v{resume.version}").replace(" ", "_")
    return Response(
        content=content.encode("utf-8"),
        media_type="text/plain",
        headers={"Content-Disposition": f"attachment; filename=\"resume_{label}.txt\""},
    )


@router.get("/resume/{resume_id}/download/pdf", summary="Download resume as PDF")
async def download_resume_pdf(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.user import Resume
    from app.services.encryption import decrypt_text
    from fastapi.responses import Response

    resume = await db.get(Resume, resume_id)
    if not resume or str(resume.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Resume not found")
    if not resume.content_encrypted:
        raise HTTPException(status_code=404, detail="No content stored")

    content = decrypt_text(resume.content_encrypted)
    label   = (resume.label or f"v{resume.version}").replace(" ", "_")

    try:
        pdf_bytes = _text_to_pdf(content, label)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=\"resume_{label}.pdf\""},
        )
    except Exception as e:
        logger.warning(f"PDF generation failed: {e} — falling back to txt")
        return Response(
            content=content.encode("utf-8"),
            media_type="text/plain",
            headers={"Content-Disposition": f"attachment; filename=\"resume_{label}.txt\""},
        )


def _text_to_pdf(text: str, title: str = "Resume") -> bytes:
    """Generate a clean PDF from plain text using reportlab."""
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    from reportlab.lib.enums import TA_LEFT

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm,  bottomMargin=2*cm,
    )

    styles = getSampleStyleSheet()
    style_normal = ParagraphStyle(
        "normal",
        parent=styles["Normal"],
        fontSize=10, leading=14,
        textColor=colors.HexColor("#1e293b"),
        fontName="Helvetica",
        spaceAfter=4,
    )
    style_heading = ParagraphStyle(
        "heading",
        parent=styles["Heading2"],
        fontSize=12, leading=16,
        textColor=colors.HexColor("#0f172a"),
        fontName="Helvetica-Bold",
        spaceBefore=10, spaceAfter=4,
    )
    style_section = ParagraphStyle(
        "section",
        parent=styles["Normal"],
        fontSize=11, leading=14,
        textColor=colors.HexColor("#0d9488"),
        fontName="Helvetica-Bold",
        spaceBefore=8, spaceAfter=2,
    )

    story = []

    # Title
    story.append(Paragraph(title.replace("_", " ").title(), ParagraphStyle(
        "title", fontSize=18, leading=22,
        textColor=colors.HexColor("#0f172a"),
        fontName="Helvetica-Bold", spaceAfter=6,
    )))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#0d9488")))
    story.append(Spacer(1, 8))

    # Parse and render text
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            story.append(Spacer(1, 4))
            continue

        # Detect section headers (ALL CAPS or ending with :)
        if stripped.upper() == stripped and len(stripped) > 3 and len(stripped) < 50:
            story.append(Paragraph(stripped, style_section))
            story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#e2e8f0")))
        elif stripped.endswith(":") and len(stripped) < 50:
            story.append(Paragraph(stripped, style_heading))
        else:
            # Escape XML special chars
            safe = stripped.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            story.append(Paragraph(safe, style_normal))

    doc.build(story)
    return buf.getvalue()