"""Routes for Agent 3 — Profile Builder Agent"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser
from app.schemas.auth import OKResponse, ProfileResponse, ProfileUpdateRequest
from app.services.audit import log_action

router = APIRouter(prefix="/profile", tags=["agent-3: profile builder"])


@router.get("/skills-graph", summary="Get skill relationships from Neo4j")
async def get_skills_graph(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    try:
        from app.services.neo4j_service import get_user_skills_graph
        return await get_user_skills_graph(user_id=str(current_user.id))
    except Exception:
        return {"nodes": [], "edges": [], "message": "Neo4j not available"}


@router.get("/", response_model=ProfileResponse, summary="Get canonical structured profile")
async def get_profile(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.user import Profile
    result = await db.execute(select(Profile).where(Profile.user_id == current_user.id))
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found — upload a resume first")
    return profile


@router.post("/build", response_model=ProfileResponse, summary="Agent 3 — Build canonical profile")
async def build_profile(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from app.agents.profile_builder import ProfileBuilderAgent
    agent = ProfileBuilderAgent(db=db, user_id=str(current_user.id))
    profile = await agent.run()
    await log_action(db, user_id=str(current_user.id), action="profile.build",
                     resource_type="profile", resource_id=str(profile.id))
    return profile


@router.patch("/", response_model=ProfileResponse, summary="Manually update profile fields")
async def update_profile(
    body: ProfileUpdateRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.user import Profile
    result = await db.execute(select(Profile).where(Profile.user_id == current_user.id))
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    if body.skills is not None:
        profile.skills = [s.model_dump() for s in body.skills]
    if body.seniority_level is not None:
        profile.seniority_level = body.seniority_level
    if body.domains is not None:
        profile.domains = body.domains
    if body.linkedin_url is not None:
        profile.linkedin_url = body.linkedin_url
    if body.preferences is not None:
        prefs = current_user.preferences or {}
        current_user.preferences = {**prefs, **body.preferences}

    try:
        from app.services.qdrant_service import upsert_profile_embedding
        await upsert_profile_embedding(profile)
    except Exception:
        pass

    await log_action(db, user_id=str(current_user.id), action="profile.update",
                     resource_type="profile", resource_id=str(profile.id))
    return profile
