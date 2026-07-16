"""
Agent 3 — Profile Builder Agent
Agent 4 — Job Discovery Agent
Agent 5 — Job Matching Agent
Agent 6 — Job Ranking Agent
"""

import hashlib
import json
import logging
import math
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core import llm
from app.core.redis_client import publish_job_discovered, publish_job_scored, publish_job_ranked
from app.models.user import Job, JobScore, Profile

logger = logging.getLogger(__name__)


# ── Agent 3: Profile Builder ──────────────────────────────────────────────────

class ProfileBuilderAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self) -> Profile:
        result = await self.db.execute(select(Profile).where(Profile.user_id == self.user_id))
        profile = result.scalar_one_or_none()
        if not profile:
            from fastapi import HTTPException
            raise HTTPException(404, "Upload a resume first")

        # Merge LinkedIn skills into profile
        if profile.linkedin_raw_json:
            li_skills = profile.linkedin_raw_json.get("skills", [])
            existing = {
                s.get("name", s) if isinstance(s, dict) else s
                for s in (profile.skills or [])
            }
            for s in li_skills:
                if s not in existing:
                    profile.skills = (profile.skills or []) + [
                        {"name": s, "confidence": 0.85, "years": None}
                    ]

        # Classify seniority if not set
        if not profile.seniority_level:
            profile.seniority_level = self._classify_seniority(profile.total_years_exp)

        # Upsert Neo4j skills graph
        try:
            from app.services.neo4j_service import upsert_user_skills
            await upsert_user_skills(self.user_id, profile.skills or [])
        except Exception as e:
            logger.warning(f"Neo4j upsert failed: {e}")

        # Re-embed into Qdrant
        try:
            from app.services.qdrant_service import upsert_profile_embedding
            point_id = await upsert_profile_embedding(profile)
            profile.qdrant_point_id = point_id
        except Exception as e:
            logger.warning(f"Qdrant re-embed failed: {e}")

        await self.db.flush()
        return profile

    def _classify_seniority(self, years: float) -> str:
        if years < 2:  return "junior"
        if years < 4:  return "mid"
        if years < 7:  return "senior"
        if years < 11: return "lead"
        return "principal"


# ── Agent 4: Job Discovery ────────────────────────────────────────────────────

class JobDiscoveryAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def enqueue(
        self,
        sources: list[str] | None = None,
        keywords: list[str] | None = None,
        location: str | None = None,
        max_per_source: int = 50,
    ) -> str:
        """Enqueue a discovery task. Returns task_id."""
        import uuid
        from app.core.redis_client import cache_set
        task_id = str(uuid.uuid4())
        task = {
            "task_id": task_id,
            "user_id": self.user_id,
            "sources": sources,
            "keywords": keywords,
            "location": location,
            "max_per_source": max_per_source,
        }
        await cache_set(f"discovery_task:{task_id}", task, ttl=3600)
        # In production a background worker would pick this up via Redis queue.
        # For local dev, run inline (blocking):
        await self._run_discovery(task)
        return task_id

    async def _run_discovery(self, task: dict) -> None:
        from app.adapters.base import get_all_adapters
        sources   = task.get("sources") or ["linkedin", "naukri", "indeed", "wellfound"]
        keywords  = task.get("keywords") or ["Java", "Spring Boot", "Microservices"]
        location  = task.get("location") or "Bangalore"
        max_per   = task.get("max_per_source", 20)
        adapters  = get_all_adapters(sources)

        total_saved = 0
        total_fetched = 0
        logger.info(f"Discovery starting — sources={sources} keywords={keywords} location={location}")

        for adapter in adapters:
            source = adapter.source_name
            try:
                jobs = await adapter.fetch(
                    keywords=keywords,
                    location=location,
                    max_results=max_per,
                )
                fetched = len(jobs)
                total_fetched += fetched
                logger.info(f"{source}: fetched {fetched} jobs")

                saved = 0
                for job_data in jobs:
                    result = await self._save_job(job_data)
                    if result:
                        saved += 1
                total_saved += saved
                logger.info(f"{source}: saved {saved} new jobs (skipped {fetched - saved} duplicates)")

            except Exception as e:
                logger.warning(f"{source} adapter failed: {type(e).__name__}: {e}")

        logger.info(f"Discovery complete — fetched={total_fetched} saved={total_saved} new jobs")

    async def _save_job(self, data: dict) -> Job | None:
        from app.models.user import JobSource

        title   = (data.get("title") or "").strip()
        company = (data.get("company") or "").strip()
        if not title or not company:
            logger.warning(f"Skipping job with missing title/company: {data}")
            return None

        content_hash = hashlib.sha256(
            f"{company.lower()}{title.lower()}{(data.get('location') or '').lower()}".encode()
        ).hexdigest()

        # Dedup check
        existing = await self.db.execute(
            select(Job).where(Job.content_hash == content_hash)
        )
        if existing.scalar_one_or_none():
            logger.debug(f"Duplicate job skipped: {title} at {company}")
            return None

        # Map string source to enum safely
        source_str = data.get("source", "manual")
        try:
            source = JobSource(source_str)
        except ValueError:
            source = JobSource.MANUAL

        job = Job(
            source=source,
            source_url=data.get("source_url"),
            source_job_id=data.get("source_job_id"),
            content_hash=content_hash,
            title=title,
            company=company,
            location=data.get("location"),
            is_remote=data.get("is_remote", False),
            salary_min=data.get("salary_min"),
            salary_max=data.get("salary_max"),
            salary_currency=data.get("salary_currency", "INR"),
            jd_text=data.get("jd_text"),
            jd_summary=data.get("jd_summary"),
            required_skills=data.get("required_skills") or [],
            tech_stack=data.get("tech_stack") or [],
            seniority_level=data.get("seniority_level"),
            domain=data.get("domain"),
            posted_at=data.get("posted_at"),
        )
        self.db.add(job)
        await self.db.flush()
        logger.info(f"Saved job: {title} at {company} [{source_str}]")

        # Embed into Qdrant
        try:
            from app.services.qdrant_service import upsert_job_embedding
            point_id = await upsert_job_embedding(job)
            job.qdrant_point_id = point_id
        except Exception as e:
            logger.warning(f"Job embed failed (non-fatal): {e}")

        # Publish to Redis stream
        try:
            await publish_job_discovered({"job_id": str(job.id), "user_id": self.user_id})
        except Exception as e:
            logger.warning(f"Redis publish failed (non-fatal): {e}")

        return job


# ── Agent 5: Job Matching ─────────────────────────────────────────────────────

WEIGHTS = {
    "skills":       0.30,
    "experience":   0.20,
    "domain":       0.15,
    "seniority":    0.10,
    "ai_exp":       0.10,
    "salary":       0.08,
    "location":     0.05,
    "architecture": 0.02,
}

AI_KEYWORDS = {
    "langgraph", "langchain", "rag", "agentic", "llm", "vector", "qdrant",
    "ollama", "langsmith", "ai agent", "genai", "openai", "llama", "ml", "mlops"
}
ARCH_KEYWORDS = {
    "microservices", "system design", "distributed", "architecture", "solution architect",
    "cloud architect", "high availability", "scalability", "design patterns"
}


class JobMatchingAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self, job_id: str) -> dict:
        profile_r = await self.db.execute(select(Profile).where(Profile.user_id == self.user_id))
        profile   = profile_r.scalar_one_or_none()
        job       = await self.db.get(Job, job_id)

        if not profile or not job:
            from fastapi import HTTPException
            raise HTTPException(404, "Profile or job not found")

        scores = self._compute_scores(profile, job)
        total  = sum(scores[k] * WEIGHTS[k] for k in WEIGHTS) * 100

        # Generate why_match explanation
        why = await self._explain(profile, job, total)
        missing, upskilling = self._missing_skills(profile, job)

        # Upsert JobScore
        existing_r = await self.db.execute(
            select(JobScore).where(JobScore.job_id == job_id, JobScore.user_id == self.user_id)
        )
        score_row = existing_r.scalar_one_or_none()
        if score_row is None:
            score_row = JobScore(job_id=job_id, user_id=self.user_id)
            self.db.add(score_row)

        score_row.match_score         = round(total, 2)
        score_row.skills_score        = round(scores["skills"] * 100, 2)
        score_row.experience_score    = round(scores["experience"] * 100, 2)
        score_row.domain_score        = round(scores["domain"] * 100, 2)
        score_row.seniority_score     = round(scores["seniority"] * 100, 2)
        score_row.ai_exp_score        = round(scores["ai_exp"] * 100, 2)
        score_row.salary_score        = round(scores["salary"] * 100, 2)
        score_row.location_score      = round(scores["location"] * 100, 2)
        score_row.architecture_score  = round(scores["architecture"] * 100, 2)
        score_row.rank_score          = round(total, 2)
        score_row.why_match           = why
        score_row.missing_skills      = missing
        score_row.upskilling_suggestions = upskilling
        await self.db.flush()

        await publish_job_scored(job_id, {"score": total, "user_id": self.user_id})

        return {
            "job_id":      job_id,
            "match_score": round(total, 2),
            "rank":        score_row.rank,
            "why_match":   why,
            "missing_skills": missing,
            "upskilling_suggestions": upskilling,
            "breakdown": {
                "skills_score":       score_row.skills_score,
                "experience_score":   score_row.experience_score,
                "domain_score":       score_row.domain_score,
                "seniority_score":    score_row.seniority_score,
                "ai_exp_score":       score_row.ai_exp_score,
                "salary_score":       score_row.salary_score,
                "location_score":     score_row.location_score,
                "architecture_score": score_row.architecture_score,
            },
            "computed_at": datetime.now(timezone.utc),
        }

    def _compute_scores(self, profile: Profile, job: Job) -> dict[str, float]:
        profile_skills = {
            (s.get("name", s) if isinstance(s, dict) else s).lower()
            for s in (profile.skills or [])
        }
        job_skills = {s.lower() for s in (job.required_skills or [])}
        tech_stack = {s.lower() for s in (job.tech_stack or [])}
        all_job_skills = job_skills | tech_stack

        # Skills match
        skills_s = len(profile_skills & all_job_skills) / max(len(all_job_skills), 1)

        # Experience
        req_exp    = job.required_years_exp or 5.0
        actual_exp = profile.total_years_exp or 0.0
        exp_s = min(actual_exp / req_exp, 1.2) if req_exp > 0 else 1.0
        exp_s = min(exp_s, 1.0)  # cap at 1.0

        # Domain
        profile_domains = {d.lower() for d in (profile.domains or [])}
        job_domain      = (job.domain or "").lower()
        domain_s = 1.0 if job_domain and any(d in job_domain or job_domain in d for d in profile_domains) else 0.3

        # Seniority
        seniority_map = {"junior": 1, "mid": 2, "senior": 3, "lead": 4, "principal": 5, "architect": 5}
        profile_lvl = seniority_map.get(profile.seniority_level or "senior", 3)
        job_lvl     = seniority_map.get(job.seniority_level or "senior", 3)
        seniority_s = max(0.0, 1.0 - abs(profile_lvl - job_lvl) * 0.25)

        # AI experience
        jd_lower = (job.jd_text or "").lower()
        ai_hits  = sum(1 for kw in AI_KEYWORDS if kw in jd_lower or kw in all_job_skills)
        profile_ai = sum(1 for kw in AI_KEYWORDS if kw in profile_skills)
        ai_s = min(profile_ai / max(ai_hits, 1), 1.0) if ai_hits > 0 else 0.5

        # Salary (placeholder — real impl reads preferences)
        salary_s = 0.8  # default neutral

        # Location
        location_s = 1.0 if job.is_remote else 0.7

        # Architecture
        arch_hits = sum(1 for kw in ARCH_KEYWORDS if kw in jd_lower)
        arch_profile = sum(1 for kw in ARCH_KEYWORDS if kw in profile_skills)
        arch_s = min(arch_profile / max(arch_hits, 1), 1.0) if arch_hits > 0 else 0.5

        return {
            "skills": skills_s,
            "experience": exp_s,
            "domain": domain_s,
            "seniority": seniority_s,
            "ai_exp": ai_s,
            "salary": salary_s,
            "location": location_s,
            "architecture": arch_s,
        }

    async def _explain(self, profile: Profile, job: Job, score: float) -> str:
        try:
            resp = await llm.complete(
                messages=[
                    llm.system("You explain job match scores in 1–2 concise sentences. Be specific about skills and domain."),
                    llm.user(
                        f"Job: {job.title} at {job.company}. "
                        f"Profile: {profile.seniority_level} with {profile.total_years_exp}yrs exp in {profile.domains}. "
                        f"Top skills: {[s.get('name',s) if isinstance(s,dict) else s for s in (profile.skills or [])[:8]]}. "
                        f"Match score: {score:.0f}%. Explain why."
                    ),
                ],
                agent="matching",
                max_tokens=120,
                temperature=0.3,
            )
            return resp.strip()
        except Exception:
            return f"{score:.0f}% match based on skills, experience, and domain alignment."

    def _missing_skills(self, profile: Profile, job: Job) -> tuple[list[str], list[str]]:
        profile_skills = {
            (s.get("name", s) if isinstance(s, dict) else s).lower()
            for s in (profile.skills or [])
        }
        required = set((job.required_skills or []) + (job.tech_stack or []))
        missing  = [s for s in required if s.lower() not in profile_skills][:6]
        upskilling = [f"Learn {s} — search Udemy or official docs" for s in missing[:3]]
        return missing, upskilling

    async def score_all_pending(self) -> int:
        from sqlalchemy import not_, exists
        stmt = select(Job).where(
            Job.is_active == True,
            ~exists(select(JobScore.id).where(
                JobScore.job_id == Job.id,
                JobScore.user_id == self.user_id
            ))
        ).limit(100)
        result = await self.db.execute(stmt)
        jobs = result.scalars().all()
        for job in jobs:
            try:
                await self.run(str(job.id))
            except Exception as e:
                logger.warning(f"Score failed for {job.id}: {e}")
        return len(jobs)


# ── Agent 6: Job Ranking ──────────────────────────────────────────────────────

class JobRankingAgent:
    def __init__(self, db: AsyncSession, user_id: str):
        self.db = db
        self.user_id = user_id

    async def run(self) -> int:
        result = await self.db.execute(
            select(JobScore).where(JobScore.user_id == self.user_id)
            .order_by(JobScore.match_score.desc())
        )
        scores = result.scalars().all()

        now = datetime.now(timezone.utc)
        for rank, score in enumerate(scores, start=1):
            job = await self.db.get(Job, score.job_id)
            recency_boost = self._recency(job.crawled_at, now) if job else 0.0
            score.rank_score = round(score.match_score + recency_boost, 2)
            score.rank = rank

        await self.db.flush()
        ranked_ids = [str(s.job_id) for s in scores]
        await publish_job_ranked(ranked_ids, self.user_id)
        return len(scores)

    def _recency(self, crawled_at: datetime | None, now: datetime) -> float:
        if not crawled_at:
            return 0.0
        if crawled_at.tzinfo is None:
            crawled_at = crawled_at.replace(tzinfo=timezone.utc)
        days = (now - crawled_at).days
        return max(0.0, 5.0 - days * 0.5)  # +5 today, 0 after 10 days