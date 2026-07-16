"""Job query helpers used by API routes."""

from sqlalchemy import select, and_, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Job, JobScore, ApplicationStatus, Application


async def get_ranked_jobs_for_user(
    db: AsyncSession,
    user_id: str,
    page: int = 1,
    page_size: int = 20,
    min_score: float = 0.0,
    source: str | None = None,
    is_remote: bool | None = None,
) -> dict:
    offset = (page - 1) * page_size

    filters = [
        JobScore.user_id == user_id,
        Job.is_active == True,
        JobScore.match_score >= min_score,
    ]
    if source:
        filters.append(Job.source == source)
    if is_remote is not None:
        filters.append(Job.is_remote == is_remote)

    stmt = (
        select(Job, JobScore)
        .join(JobScore, JobScore.job_id == Job.id)
        .where(and_(*filters))
        .order_by(desc(JobScore.rank_score))
        .offset(offset)
        .limit(page_size)
    )
    result = await db.execute(stmt)
    rows = result.all()

    count_stmt = (
        select(func.count())
        .select_from(Job)
        .join(JobScore, JobScore.job_id == Job.id)
        .where(and_(*filters))
    )
    total = (await db.execute(count_stmt)).scalar_one()

    items = []
    for job, score in rows:
        item = {
            "id":               str(job.id),
            "source":           job.source.value if job.source else None,
            "source_url":       job.source_url,
            "title":            job.title,
            "company":          job.company,
            "location":         job.location,
            "is_remote":        job.is_remote,
            "salary_min":       job.salary_min,
            "salary_max":       job.salary_max,
            "salary_currency":  job.salary_currency,
            "jd_summary":       job.jd_summary,
            "required_skills":  job.required_skills,
            "tech_stack":       job.tech_stack,
            "seniority_level":  job.seniority_level,
            "domain":           job.domain,
            "posted_at":        job.posted_at,
            "crawled_at":       job.crawled_at,
            "match_score":      score.match_score,
            "rank":             score.rank,
            "why_match":        score.why_match,
            "missing_skills":   score.missing_skills,
            "upskilling_suggestions": score.upskilling_suggestions,
        }
        items.append(item)

    return {"items": items, "total": total, "page": page, "page_size": page_size}


async def get_job_with_score(db: AsyncSession, job_id: str, user_id: str) -> dict:
    stmt = (
        select(Job, JobScore)
        .join(JobScore, and_(JobScore.job_id == Job.id, JobScore.user_id == user_id))
        .where(Job.id == job_id)
    )
    result = await db.execute(stmt)
    row = result.first()

    if not row:
        # Return job without score if not yet scored
        job = await db.get(Job, job_id)
        if not job:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Job not found")
        return {"id": str(job.id), "title": job.title, "company": job.company,
                "match_score": None, "rank": None}

    job, score = row
    return {
        "id":               str(job.id),
        "source":           job.source.value if job.source else None,
        "source_url":       job.source_url,
        "title":            job.title,
        "company":          job.company,
        "location":         job.location,
        "is_remote":        job.is_remote,
        "salary_min":       job.salary_min,
        "salary_max":       job.salary_max,
        "salary_currency":  job.salary_currency,
        "jd_text":          job.jd_text,
        "jd_summary":       job.jd_summary,
        "required_skills":  job.required_skills,
        "tech_stack":       job.tech_stack,
        "seniority_level":  job.seniority_level,
        "domain":           job.domain,
        "posted_at":        job.posted_at,
        "crawled_at":       job.crawled_at,
        "match_score":      score.match_score,
        "rank":             score.rank,
        "why_match":        score.why_match,
        "missing_skills":   score.missing_skills,
        "upskilling_suggestions": score.upskilling_suggestions,
        "breakdown": {
            "skills_score":       score.skills_score,
            "experience_score":   score.experience_score,
            "domain_score":       score.domain_score,
            "seniority_score":    score.seniority_score,
            "ai_exp_score":       score.ai_exp_score,
            "salary_score":       score.salary_score,
            "location_score":     score.location_score,
            "architecture_score": score.architecture_score,
        },
    }
