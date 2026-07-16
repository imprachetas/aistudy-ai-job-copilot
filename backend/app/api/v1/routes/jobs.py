"""
Routes for:
  Agent 4  — Job Discovery Agent
  Agent 5  — Job Matching Agent
  Agent 6  — Job Ranking Agent
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser
from app.schemas.auth import (
    JobDiscoverRequest, JobListResponse, JobScoreResponse,
    JobWithScoreResponse, OKResponse,
)
from app.services.audit import log_action

router = APIRouter(prefix="/jobs", tags=["agents-4-5-6: discovery & scoring"])


@router.post("/discover", response_model=OKResponse, summary="Agent 4 — Trigger job discovery")
async def trigger_discovery(
    body: JobDiscoverRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    import asyncio
    from app.agents.job_discovery import JobDiscoveryAgent

    user_id = str(current_user.id)
    sources  = body.sources or ["linkedin", "naukri", "indeed", "wellfound"]
    keywords = body.keywords or ["Java", "Spring Boot", "Microservices"]
    location = body.location or "Bangalore"
    max_per  = body.max_per_source or 20

    await log_action(db, user_id=user_id, action="jobs.discover",
                     extra={"sources": sources, "keywords": keywords})

    # Run discovery in background so the HTTP request returns immediately
    async def _run_in_background():
        from app.core.database import AsyncSessionLocal
        async with AsyncSessionLocal() as bg_db:
            async with bg_db.begin():
                agent = JobDiscoveryAgent(db=bg_db, user_id=user_id)
                await agent._run_discovery({
                    "sources":        sources,
                    "keywords":       keywords,
                    "location":       location,
                    "max_per_source": max_per,
                })
                # Auto score and rank after discovery
                from app.agents.job_matching import JobMatchingAgent
                from app.agents.job_ranking  import JobRankingAgent
                match_agent = JobMatchingAgent(db=bg_db, user_id=user_id)
                rank_agent  = JobRankingAgent(db=bg_db,  user_id=user_id)
                await match_agent.score_all_pending()
                await rank_agent.run()

    asyncio.create_task(_run_in_background())
    return OKResponse(message=f"Discovery started for {len(sources)} sources. Jobs will appear within 30-60 seconds.")


@router.get("/", response_model=JobListResponse, summary="Get ranked job list")
async def list_jobs(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    min_score: float = Query(default=0.0, ge=0.0, le=100.0),
    source: str | None = Query(default=None),
    is_remote: bool | None = Query(default=None),
):
    from app.services.job_service import get_ranked_jobs_for_user
    return await get_ranked_jobs_for_user(
        db=db, user_id=str(current_user.id),
        page=page, page_size=page_size,
        min_score=min_score, source=source, is_remote=is_remote,
    )


@router.post("/score-batch", response_model=OKResponse, summary="Agent 5 — Batch score all unscored jobs")
async def score_batch(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.job_matching import JobMatchingAgent
    agent = JobMatchingAgent(db=db, user_id=str(current_user.id))
    count = await agent.score_all_pending()
    return OKResponse(message=f"Scored {count} jobs")


@router.post("/rank", response_model=OKResponse, summary="Agent 6 — Re-rank all scored jobs")
async def rank_jobs(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.job_ranking import JobRankingAgent
    agent = JobRankingAgent(db=db, user_id=str(current_user.id))
    count = await agent.run()
    await log_action(db, user_id=str(current_user.id), action="jobs.rank", extra={"count": count})
    return OKResponse(message=f"Ranked {count} jobs")


@router.get("/{job_id}", response_model=JobWithScoreResponse, summary="Get job with match score")
async def get_job(
    job_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.services.job_service import get_job_with_score
    return await get_job_with_score(db=db, job_id=job_id, user_id=str(current_user.id))


@router.post("/{job_id}/score", response_model=JobScoreResponse, summary="Agent 5 — Score a specific job")
async def score_job(
    job_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.job_matching import JobMatchingAgent
    agent = JobMatchingAgent(db=db, user_id=str(current_user.id))
    return await agent.run(job_id=job_id)


@router.get("/{job_id}/similar", summary="Find semantically similar jobs")
async def find_similar_jobs(
    job_id: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    top_k: int = Query(default=5, ge=1, le=20),
):
    from app.services.qdrant_service import find_similar_jobs as _find
    return await _find(job_id=job_id, user_id=str(current_user.id), top_k=top_k)