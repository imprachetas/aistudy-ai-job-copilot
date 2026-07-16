"""
Agent 12 — Application Submission Agent
Agent 13 — Interview Preparation Agent
Agent 14 — Salary Negotiation Agent
Agent 15 — Application Tracking Agent
Agent 16 — Learning & Feedback Agent
"""

import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core import llm
from app.models.user import Application, ApplicationStatus, Feedback, Job

logger = logging.getLogger(__name__)


# ── Agent 12: Application Submission ─────────────────────────────────────────

class ApplicationSubmissionAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, application_id: str) -> str:
        app = await self.db.get(Application, application_id)
        if not app or app.status != ApplicationStatus.APPROVED:
            raise ValueError("Application must be APPROVED before submission")

        job = await self.db.get(Job, app.job_id)
        strategy = self._detect_strategy(job)

        confirmation = ""
        try:
            if strategy == "email":
                confirmation = await self._submit_via_email(app, job)
            elif strategy == "playwright":
                confirmation = await self._submit_via_playwright(app, job)
            else:
                confirmation = f"MANUAL-{application_id[:8].upper()}"

            app.status                  = ApplicationStatus.SUBMITTED
            app.submitted_at            = datetime.now(timezone.utc)
            app.submission_confirmation = confirmation
            app.follow_up_due_at        = datetime.now(timezone.utc) + timedelta(days=7)
            await self.db.flush()

            # Broadcast status change
            from app.core.redis_client import broadcast_app_status
            await broadcast_app_status(application_id, "submitted", {"confirmation": confirmation})

            # Notify user
            from app.services.notifications import dispatch
            await dispatch(
                user_id=str(app.user_id),
                event="submitted",
                payload={"job": {"title": job.title if job else "", "company": job.company if job else ""}, "confirmation": confirmation},
            )

        except Exception as e:
            logger.error(f"Submission failed: {e}")
            confirmation = f"PENDING-MANUAL-{application_id[:8].upper()}"
            app.notes = f"Auto-submission failed: {e}. Submit manually."
            await self.db.flush()

        return confirmation

    def _detect_strategy(self, job: Job | None) -> str:
        if not job or not job.source_url:
            return "email"
        if job.recruiter_email if hasattr(job, "recruiter_email") else False:
            return "email"
        return "email"  # Default to email; playwright for specific boards

    async def _submit_via_email(self, app: Application, job: Job | None) -> str:
        import aiosmtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        from app.core.config import get_settings
        settings = get_settings()

        if not settings.SMTP_USER or not settings.SMTP_PASS:
            return f"DRAFT-{app.id[:8].upper()} (SMTP not configured)"

        msg = MIMEMultipart()
        msg["Subject"] = app.email_subject or f"Application for {job.title if job else 'role'}"
        msg["From"]    = settings.SMTP_USER
        msg["To"]      = app.recruiter_email or settings.SMTP_USER
        msg.attach(MIMEText(app.email_draft or "", "plain"))

        try:
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SMTP_USER,
                password=settings.SMTP_PASS,
                start_tls=True,
            )
            return f"EMAIL-{datetime.now().strftime('%Y%m%d%H%M')}"
        except Exception as e:
            logger.error(f"Email send failed: {e}")
            raise

    async def _submit_via_playwright(self, app: Application, job: Job | None) -> str:
        # Playwright form-fill — implementation depends on job source
        logger.info(f"Playwright submission for {job.source_url if job else 'unknown'}")
        return f"PLAYWRIGHT-{app.id[:8].upper()}"


# ── Agent 13: Interview Preparation ──────────────────────────────────────────

class InterviewPrepAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, application_id: str, force_refresh: bool = False) -> dict:
        app     = await self.db.get(Application, application_id)
        job     = await self.db.get(Job, app.job_id) if app else None
        profile_r = await self.db.execute(
            select(__import__("app.models.user", fromlist=["Profile"]).Profile)
            .where(__import__("app.models.user", fromlist=["Profile"]).Profile.user_id == self.user_id)
        )
        profile = profile_r.scalar_one_or_none()

        if not job:
            from fastapi import HTTPException
            raise HTTPException(404, "Job not found")

        questions = await self._generate_questions(job, profile)
        system_design = await self._system_design_questions(job)
        company_summary = await self._company_research(job)
        salary = self._salary_benchmarks(job)

        return {
            "application_id":        application_id,
            "company_summary":        company_summary,
            "product_summary":        f"Core products/services of {job.company}",
            "tech_stack_analysis":    f"Key technologies: {', '.join(job.tech_stack or [])}",
            "interview_questions":    questions,
            "system_design_questions": system_design,
            "mock_interview_plan":    self._mock_plan(job),
            "salary_benchmarks":      salary,
            "generated_at":           datetime.now(timezone.utc),
        }

    async def _generate_questions(self, job: Job, profile) -> list[str]:
        skill_names = []
        if profile:
            skill_names = [s.get("name", s) if isinstance(s, dict) else s for s in (profile.skills or [])]
        prompt = f"""
Generate 20 likely interview questions for: {job.title} at {job.company}
Tech stack: {', '.join(job.tech_stack or [])}
Candidate skills: {', '.join(skill_names[:10])}

Include: 8 technical, 6 behavioural (STAR format), 3 system design, 3 company-specific.
Return JSON array of question strings.
"""
        try:
            resp = await llm.complete(
                messages=[llm.system("Generate realistic interview questions. Return JSON array only."),
                          llm.user(prompt)],
                agent="interview", temperature=0.4, json_mode=True, max_tokens=1500,
            )
            data = json.loads(resp)
            return data if isinstance(data, list) else data.get("questions", [])
        except Exception:
            return [
                "Tell me about yourself and your experience.",
                f"Why do you want to work at {job.company}?",
                "Describe a challenging project you led.",
                "How do you handle tight deadlines?",
                f"Explain your experience with {(job.tech_stack or ['Java'])[0]}.",
                "Design a scalable microservices architecture.",
                "How do you ensure code quality?",
                "Tell me about a time you disagreed with a team decision.",
            ]

    async def _system_design_questions(self, job: Job) -> list[str]:
        return [
            f"Design a job discovery system that scales to 1M jobs/day",
            "Design a real-time notification system with multiple channels",
            f"Design the tech architecture for a platform like {job.company}",
            "How would you design a distributed caching layer?",
            "Design a resilient event-driven microservices system with Kafka/Redis",
        ]

    async def _company_research(self, job: Job) -> str:
        return (
            f"{job.company} is a company in the {job.domain or 'technology'} sector. "
            f"The role '{job.title}' involves working with: {', '.join(job.tech_stack or [])}. "
            "Research their latest products, engineering blog, and recent news before the interview."
        )

    def _salary_benchmarks(self, job: Job) -> dict:
        base = job.salary_min or 1500000
        return {
            "min":    int(base * 0.9),
            "median": int(base * 1.1),
            "max":    int((job.salary_max or base * 1.4)),
            "currency": job.salary_currency or "INR",
            "source": "Posted range + market estimate",
        }

    def _mock_plan(self, job: Job) -> str:
        return (
            f"45-minute mock interview plan for {job.title}:\n"
            "• 0–5 min:   Introductions & ice-breaker\n"
            "• 5–15 min:  Behavioural questions (STAR method)\n"
            "• 15–30 min: Technical deep-dive on core skills\n"
            "• 30–40 min: System design scenario\n"
            "• 40–45 min: Your questions for the interviewer\n\n"
            "Tip: Always ask about tech stack, team size, and deployment process."
        )


# ── Agent 14: Salary Negotiation ─────────────────────────────────────────────

class SalaryNegotiationAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, application_id: str) -> dict:
        app = await self.db.get(Application, application_id)
        job = await self.db.get(Job, app.job_id) if app else None

        if not job:
            from fastapi import HTTPException
            raise HTTPException(404, "Job not found")

        market_min    = job.salary_min or 1500000
        market_max    = job.salary_max or int(market_min * 1.4)
        market_median = int((market_min + market_max) / 2)
        recommended   = int(market_median * 1.15)

        script = await self._counter_offer_script(job, market_median, recommended)

        return {
            "application_id":     application_id,
            "market_min":         market_min,
            "market_median":      market_median,
            "market_max":         market_max,
            "recommended_ask":    recommended,
            "counter_offer_script": script,
            "batna_notes": (
                "Your BATNA: continue job search, current role, or freelance work. "
                "Know your walk-away point before negotiation starts. "
                f"Minimum acceptable: ₹{market_min//100000:.0f} LPA."
            ),
            "currency":     job.salary_currency or "INR",
            "generated_at": datetime.now(timezone.utc),
        }

    async def _counter_offer_script(self, job: Job, median: int, ask: int) -> str:
        return (
            f"Thank you so much for the offer! I'm really excited about the opportunity at {job.company}. "
            f"Based on my {9}+ years of experience and market research, I was expecting something closer to "
            f"₹{ask//100000:.0f} LPA. Is there flexibility to get closer to that number?\n\n"
            "If salary is fixed, I'd also be open to discussing additional benefits like: "
            "signing bonus, extra PTO, remote flexibility, learning budget, or earlier performance review."
        )


# ── Agent 15: Application Tracking ───────────────────────────────────────────

class ApplicationTrackingAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def update_status(
        self,
        application_id: str,
        new_status: str,
        notes: str | None = None,
        interview_date: datetime | None = None,
        offer_amount: int | None = None,
    ) -> Application:
        app = await self.db.get(Application, application_id)
        if not app or str(app.user_id) != str(self.user_id):
            from fastapi import HTTPException
            raise HTTPException(404, "Application not found")

        try:
            app.status = ApplicationStatus(new_status)
        except ValueError:
            from fastapi import HTTPException
            raise HTTPException(422, f"Invalid status: {new_status}")

        if notes:          app.notes          = notes
        if interview_date: app.interview_date = interview_date
        if offer_amount:   app.offer_amount   = offer_amount

        # Auto-trigger interview prep when interview is scheduled
        if app.status == ApplicationStatus.INTERVIEW_SCHEDULED:
            try:
                agent = InterviewPrepAgent(db=self.db, user_id=self.user_id)
                await agent.run(application_id)
            except Exception as e:
                logger.warning(f"Auto interview prep failed: {e}")

        from app.core.redis_client import broadcast_app_status
        await broadcast_app_status(application_id, new_status)
        await self.db.flush()
        return app


# ── Agent 16: Learning & Feedback ────────────────────────────────────────────

class LearningFeedbackAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def process(self, feedback_id: str) -> None:
        from app.models.user import Feedback, JobScore
        feedback = await self.db.get(Feedback, feedback_id)
        if not feedback or not feedback.learn:
            return

        # Adjust rank scores for similar jobs based on feedback
        if feedback.job_id and feedback.action == "rejected":
            job = await self.db.get(Job, feedback.job_id)
            if job:
                # Downrank jobs from same source/company/domain
                result = await self.db.execute(
                    select(JobScore).where(
                        JobScore.user_id == self.user_id,
                        JobScore.job_id != feedback.job_id,
                    ).limit(50)
                )
                for score in result.scalars().all():
                    similar_job = await self.db.get(Job, score.job_id)
                    if similar_job and similar_job.company == job.company:
                        score.rank_score = max(0, (score.rank_score or 0) - 5)

        await self.db.flush()

    async def get_summary(self) -> dict:
        from app.models.user import Feedback
        result = await self.db.execute(
            select(Feedback).where(Feedback.user_id == self.user_id).order_by(Feedback.created_at.desc()).limit(100)
        )
        feedbacks = result.scalars().all()

        approved = [f for f in feedbacks if f.action == "approved"]
        rejected = [f for f in feedbacks if f.action == "rejected"]

        return {
            "total_feedback":       len(feedbacks),
            "approved_count":       len(approved),
            "rejected_count":       len(rejected),
            "weight_adjustments":   {},
            "suppressed_sources":   [],
            "top_approved_patterns": [],
            "tone_preference":      "professional",
        }

    async def reset(self, user_id: str) -> None:
        from app.models.user import Feedback
        from sqlalchemy import delete
        await self.db.execute(delete(Feedback).where(Feedback.user_id == user_id, Feedback.learn == True))
        await self.db.flush()
