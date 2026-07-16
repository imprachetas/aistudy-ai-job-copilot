"""
Agent 7  — Resume Customisation Agent
Agent 8  — Cover Letter Agent
Agent 9  — Recruiter Outreach Agent
Agent 10 — Email Drafting Agent
Agent 11 — Approval Gate Agent
"""

import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core import llm
from app.models.user import (
    Application, ApplicationStatus, CoverLetter, Job,
    OutreachMsg, Profile, Resume,
)

logger = logging.getLogger(__name__)


# ── Agent 7: Resume Customisation ─────────────────────────────────────────────

class ResumeCustomisationAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, job_id: str) -> Resume:
        profile_r = await self.db.execute(select(Profile).where(Profile.user_id == self.user_id))
        profile   = profile_r.scalar_one_or_none()
        job       = await self.db.get(Job, job_id)

        if not profile or not job:
            from fastapi import HTTPException
            raise HTTPException(404, "Profile or job not found")

        # Get original resume text
        latest_r = await self.db.execute(
            select(Resume)
            .where(Resume.user_id == self.user_id, Resume.label == "original")
            .order_by(Resume.created_at.desc())
            .limit(1)
        )
        original = latest_r.scalar_one_or_none()
        base_text = ""
        if original and original.content_encrypted:
            from app.services.encryption import decrypt_text
            base_text = decrypt_text(original.content_encrypted)

        customised_text, keywords = await self._customise(base_text, profile, job)

        from app.services.encryption import encrypt_text
        from sqlalchemy import func as sqlfunc
        count_r = await self.db.execute(
            select(sqlfunc.count()).select_from(Resume).where(Resume.user_id == self.user_id)
        )
        version = (count_r.scalar_one() or 0) + 1

        resume = Resume(
            user_id=self.user_id,
            version=version,
            label=f"customised-{job.company[:20]}",
            content_encrypted=encrypt_text(customised_text),
            created_for_job_id=job_id,
            keyword_changes=keywords,
        )
        self.db.add(resume)
        await self.db.flush()
        return resume

    async def _customise(self, base_text: str, profile: Profile, job: Job) -> tuple[str, list[str]]:
        skill_names = [s.get("name", s) if isinstance(s, dict) else s for s in (profile.skills or [])]
        prompt = f"""You are an expert resume writer. Customise this resume for the job below.
CRITICAL RULES:
- Never fabricate experience, companies, or dates
- Only rephrase and reorder existing content
- Inject relevant keywords from the JD into summary and skills sections
- Keep all factual content accurate

JOB: {job.title} at {job.company}
REQUIRED SKILLS: {', '.join((job.required_skills or [])[:15])}
JD SUMMARY: {(job.jd_text or '')[:1000]}

CURRENT RESUME:
{base_text[:3000] or f"Skills: {', '.join(skill_names[:20])}"}

Return ONLY a JSON object with exactly these two keys:
{{"resume": "full customised resume text as a single string", "keywords_added": ["keyword1", "keyword2"]}}"""

        try:
            resp = await llm.complete(
                messages=[llm.system("You are an expert resume customiser. Return only valid JSON with keys: resume (string) and keywords_added (array)."),
                          llm.user(prompt)],
                agent="resume", temperature=0.2, json_mode=True, max_tokens=3000,
            )
            # Strip markdown fences if present
            import re
            clean = resp.strip()
            if clean.startswith("```"):
                clean = re.sub(r"^```(?:json)?\s*", "", clean)
                clean = re.sub(r"\s*```$", "", clean.strip())

            data = json.loads(clean)

            # Safely extract — LLM sometimes returns wrong types
            resume_text = data.get("resume", "")
            if isinstance(resume_text, dict):
                # LLM returned nested object — flatten to string
                resume_text = json.dumps(resume_text)
            if not isinstance(resume_text, str) or not resume_text.strip():
                resume_text = base_text  # fallback to original

            keywords = data.get("keywords_added", [])
            if not isinstance(keywords, list):
                keywords = []

            return resume_text, keywords

        except Exception as e:
            logger.warning(f"Resume customisation LLM failed: {e} — returning original")
            return base_text, []


# ── Agent 8: Cover Letter ─────────────────────────────────────────────────────

class CoverLetterAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, job_id: str, tone: str | None = None, custom_notes: str | None = None) -> CoverLetter:
        profile_r = await self.db.execute(select(Profile).where(Profile.user_id == self.user_id))
        profile   = profile_r.scalar_one_or_none()
        job       = await self.db.get(Job, job_id)

        detected_tone = tone or self._detect_tone(job)
        content = await self._generate(profile, job, detected_tone, custom_notes)

        cl = CoverLetter(
            user_id=self.user_id,
            job_id=job_id,
            content=content,
            tone=detected_tone,
            version=1,
        )
        self.db.add(cl)
        await self.db.flush()
        return cl

    async def regenerate(self, existing: CoverLetter, feedback: str | None, tone: str | None) -> CoverLetter:
        profile_r = await self.db.execute(select(Profile).where(Profile.user_id == self.user_id))
        profile = profile_r.scalar_one_or_none()
        job     = await self.db.get(Job, existing.job_id)
        new_tone = tone or existing.tone
        extra = f"\nUser feedback on previous version: {feedback}" if feedback else ""
        content = await self._generate(profile, job, new_tone, extra)

        new_cl = CoverLetter(
            user_id=self.user_id,
            job_id=existing.job_id,
            content=content,
            tone=new_tone,
            version=(existing.version or 1) + 1,
        )
        self.db.add(new_cl)
        await self.db.flush()
        return new_cl

    def _detect_tone(self, job: Job | None) -> str:
        if not job:
            return "professional"
        name = (job.company or "").lower()
        domain = (job.domain or "").lower()
        if "bfsi" in domain or "bank" in name or "finance" in name:
            return "professional"
        if any(w in name for w in ["startup", "labs", "io", "ai"]):
            return "casual"
        return "professional"

    async def _generate(self, profile: Profile | None, job: Job | None, tone: str, extra: str | None) -> str:
        skill_names = [s.get("name", s) if isinstance(s, dict) else s for s in ((profile.skills if profile else None) or [])]
        prompt = f"""
Write a {tone} cover letter for this job application.

Structure (3 paragraphs):
1. Hook: Reference {(job.company if job else 'the company')}'s mission/product and show genuine interest
2. Value prop: Highlight top 3 matching skills from the applicant's background
3. CTA: Specific ask with enthusiasm

Applicant profile:
- Seniority: {profile.seniority_level if profile else 'Senior'}
- Experience: {profile.total_years_exp if profile else 0} years
- Domains: {profile.domains if profile else []}
- Top skills: {skill_names[:10]}

Job: {job.title if job else 'Software Engineer'} at {job.company if job else 'Company'}
JD: {(job.jd_text or '')[:1000] if job else ''}
{extra or ''}

Write the cover letter now. No placeholders like [Your Name] — write in first person naturally.
"""
        try:
            return await llm.complete(
                messages=[llm.system("You write compelling cover letters."), llm.user(prompt)],
                agent="cover_letter", temperature=0.6, max_tokens=600,
            )
        except Exception as e:
            logger.error(f"Cover letter LLM failed: {e}")
            return f"Dear Hiring Manager,\n\nI am excited to apply for the {job.title if job else 'role'} position...\n\n[Cover letter generation failed — please edit manually]"


# ── Agent 9: Recruiter Outreach ───────────────────────────────────────────────

class RecruiterOutreachAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, job_id: str, channel: str, recruiter_name: str | None, recruiter_email: str | None) -> OutreachMsg:
        profile_r = await self.db.execute(select(Profile).where(Profile.user_id == self.user_id))
        profile   = profile_r.scalar_one_or_none()
        job       = await self.db.get(Job, job_id)

        subjects, body = await self._generate(profile, job, channel, recruiter_name)

        msg = OutreachMsg(
            user_id=self.user_id,
            job_id=job_id,
            channel=channel,
            subject_variants=subjects,
            body=body,
        )
        self.db.add(msg)
        await self.db.flush()
        return msg

    async def _generate(self, profile, job, channel, recruiter_name) -> tuple[list[str], str]:
        limit  = "Keep body under 300 words (LinkedIn limit)." if channel == "linkedin" else "Keep body under 400 words."
        prompt = f"""
Generate recruiter outreach for a {channel} message.
{limit}

Recipient: {recruiter_name or 'Hiring Manager'} at {job.company if job else 'the company'}
Role: {job.title if job else 'the open role'}
Sender background: {profile.seniority_level if profile else 'Senior'} developer, {profile.total_years_exp if profile else 9}yrs exp

Return JSON:
{{
  "subjects": ["Direct subject", "Question hook subject", "Mutual connection angle subject"],
  "body": "Full message body"
}}
"""
        try:
            resp = await llm.complete(
                messages=[llm.system("Write professional recruiter outreach. Return only JSON."), llm.user(prompt)],
                temperature=0.5, json_mode=True, max_tokens=600,
            )
            data = json.loads(resp)
            return data.get("subjects", ["Application for the role"]), data.get("body", "")
        except Exception as e:
            logger.error(f"Outreach LLM failed: {e}")
            return [f"Application for {job.title if job else 'role'}"], "Hi, I'd like to connect regarding the opportunity."


# ── Agent 10: Email Drafting ──────────────────────────────────────────────────

class EmailDraftingAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, job_id: str) -> Application:
        job = await self.db.get(Job, job_id)
        if not job:
            from fastapi import HTTPException
            raise HTTPException(404, "Job not found")

        # Get latest customised resume + cover letter for this job
        resume_r = await self.db.execute(
            select(Resume)
            .where(Resume.user_id == self.user_id, Resume.created_for_job_id == job_id)
            .order_by(Resume.created_at.desc()).limit(1)
        )
        resume = resume_r.scalar_one_or_none()

        cl_r = await self.db.execute(
            select(CoverLetter)
            .where(CoverLetter.user_id == self.user_id, CoverLetter.job_id == job_id)
            .order_by(CoverLetter.created_at.desc()).limit(1)
        )
        cover_letter = cl_r.scalar_one_or_none()

        subject, body = await self._draft_email(job, cover_letter)

        app = Application(
            user_id=self.user_id,
            job_id=job_id,
            resume_id=resume.id if resume else None,
            cover_letter_id=cover_letter.id if cover_letter else None,
            status=ApplicationStatus.DRAFT_READY,
            email_subject=subject,
            email_draft=body,
        )
        self.db.add(app)
        await self.db.flush()
        return app

    async def _draft_email(self, job: Job, cl: CoverLetter | None) -> tuple[str, str]:
        cover_text = cl.content if cl else "[Cover letter not yet generated]"
        prompt = f"""
Draft a professional job application email.
Job: {job.title} at {job.company}
Recruiter email: {job.source_url or 'jobs@company.com'}

The email should:
1. Have a clear, professional subject line
2. Include a brief introduction referencing the role
3. Attach / reference the cover letter below
4. Be concise (under 200 words)

Cover letter content:
{cover_text[:1200]}

Return JSON: {{"subject": "email subject line", "body": "full email body"}}
"""
        try:
            resp = await llm.complete(
                messages=[llm.system("Draft professional job application emails. Return only JSON."), llm.user(prompt)],
                temperature=0.3, json_mode=True, max_tokens=500,
            )
            data = json.loads(resp)
            return data.get("subject", f"Application for {job.title}"), data.get("body", "")
        except Exception as e:
            logger.error(f"Email draft LLM failed: {e}")
            return f"Application for {job.title} at {job.company}", f"Dear Hiring Manager,\n\nPlease find my application for {job.title}.\n\nBest regards"


# ── Agent 11: Approval Gate ───────────────────────────────────────────────────

class ApprovalGateAgent:
    def __init__(self, db: AsyncSession, user_id: str | None):
        self.db = db
        self.user_id = user_id

    async def request_approval(self, application_id: str) -> None:
        app = await self.db.get(Application, application_id)
        if not app:
            return

        app.status = ApplicationStatus.PENDING_APPROVAL
        app.approval_notified_at = datetime.now(timezone.utc)

        # Set 48h Redis timeout
        from app.core.redis_client import enqueue_approval
        await enqueue_approval(application_id)

        # Get job for notification payload
        job = await self.db.get(Job, app.job_id)

        # Dispatch notifications
        from app.services.notifications import dispatch
        await dispatch(
            user_id=str(app.user_id),
            event="approval_ready",
            payload={
                "application": {"id": application_id, "email_subject": app.email_subject},
                "job": {"title": job.title if job else "", "company": job.company if job else ""},
            },
        )
        await self.db.flush()

    async def approve(self, application_id: str, edits: dict | None = None) -> None:
        app = await self.db.get(Application, application_id)
        if not app:
            return

        # Apply any user edits
        if edits:
            if "email_body"    in edits: app.email_draft    = edits["email_body"]
            if "email_subject" in edits: app.email_subject  = edits["email_subject"]

        app.status      = ApplicationStatus.APPROVED
        app.approved_at = datetime.now(timezone.utc)

        from app.core.redis_client import set_approval_status
        await set_approval_status(application_id, "approved")
        await self.db.flush()

        # Trigger submission agent
        from app.agents.application_agents import ApplicationSubmissionAgent
        submission_agent = ApplicationSubmissionAgent(db=self.db, user_id=str(app.user_id))
        await submission_agent.run(application_id=application_id)

    async def reject(self, application_id: str, reason: str | None, learn: bool = True) -> None:
        from app.models.user import Feedback
        app = await self.db.get(Application, application_id)
        if not app:
            return

        app.status         = ApplicationStatus.REJECTED
        app.rejected_at    = datetime.now(timezone.utc)
        app.rejection_reason = reason

        from app.core.redis_client import set_approval_status
        await set_approval_status(application_id, "rejected")

        if learn and reason:
            feedback = Feedback(
                user_id=app.user_id,
                application_id=application_id,
                job_id=app.job_id,
                action="rejected",
                reason=reason,
                learn=True,
            )
            self.db.add(feedback)
        await self.db.flush()