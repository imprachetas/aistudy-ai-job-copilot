"""
Qdrant vector store service.
Collections: profiles, jobs
Embedding: sentence-transformers/all-MiniLM-L6-v2 (local, ~80 MB, no API key needed)
"""

import logging
import uuid
from typing import Any

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

_client = None
_model  = None
VECTOR_DIM = 384   # all-MiniLM-L6-v2 output dimension


def get_client():
    global _client
    if _client is None:
        from qdrant_client import QdrantClient
        _client = QdrantClient(url=settings.QDRANT_URL)
    return _client


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def embed(text: str) -> list[float]:
    return get_model().encode(text, normalize_embeddings=True).tolist()


# ── Collection bootstrap ───────────────────────────────────────────────────────

async def ensure_collections() -> None:
    """Create Qdrant collections if they don't exist. Called on app startup."""
    from qdrant_client.models import Distance, VectorParams

    client = get_client()
    existing = client.get_collections()
    existing_names = {c.name for c in existing.collections}

    for name in [settings.QDRANT_COLLECTION_PROFILES, settings.QDRANT_COLLECTION_JOBS]:
        if name not in existing_names:
            client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
            )
            logger.info(f"Qdrant collection '{name}' created")
        else:
            logger.info(f"Qdrant collection '{name}' already exists")


# ── Profile embeddings ─────────────────────────────────────────────────────────

async def upsert_profile_embedding(profile: Any) -> str:
    from qdrant_client.models import PointStruct
    text     = _profile_to_text(profile)
    vector   = embed(text)
    point_id = str(profile.qdrant_point_id or uuid.uuid4())

    get_client().upsert(
        collection_name=settings.QDRANT_COLLECTION_PROFILES,
        points=[PointStruct(
            id=point_id,
            vector=vector,
            payload={
                "user_id":   str(profile.user_id),
                "skills":    profile.skills or [],
                "domains":   profile.domains or [],
                "seniority": profile.seniority_level,
                "years_exp": profile.total_years_exp,
            },
        )],
    )
    return point_id


async def delete_profile_embedding(point_id: str) -> None:
    from qdrant_client.models import PointIdsList
    get_client().delete(
        collection_name=settings.QDRANT_COLLECTION_PROFILES,
        points_selector=PointIdsList(points=[point_id]),
    )


# ── Job embeddings ─────────────────────────────────────────────────────────────

async def upsert_job_embedding(job: Any) -> str:
    from qdrant_client.models import PointStruct
    text     = _job_to_text(job)
    vector   = embed(text)
    point_id = str(job.qdrant_point_id or uuid.uuid4())

    get_client().upsert(
        collection_name=settings.QDRANT_COLLECTION_JOBS,
        points=[PointStruct(
            id=point_id,
            vector=vector,
            payload={
                "job_id":  str(job.id),
                "title":   job.title,
                "company": job.company,
                "skills":  job.required_skills or [],
                "domain":  job.domain,
            },
        )],
    )
    return point_id


async def semantic_match_score(profile: Any, job: Any) -> float:
    """Cosine similarity between profile and job embeddings (0.0–1.0)."""
    p_vec = embed(_profile_to_text(profile))
    j_vec = embed(_job_to_text(job))
    dot   = sum(a * b for a, b in zip(p_vec, j_vec))
    return round(float(dot), 4)


async def find_similar_jobs(job_id: str, user_id: str, top_k: int = 5) -> list[dict]:
    from qdrant_client.models import Filter, FieldCondition, MatchValue
    results = get_client().search(
        collection_name=settings.QDRANT_COLLECTION_JOBS,
        query_vector=embed(job_id),
        limit=top_k + 1,
    )
    return [
        {"job_id": r.payload.get("job_id"), "score": round(r.score, 3)}
        for r in results
        if r.payload.get("job_id") != job_id
    ][:top_k]


# ── Text builders ──────────────────────────────────────────────────────────────

def _profile_to_text(profile: Any) -> str:
    skills  = [s.get("name", s) if isinstance(s, dict) else s for s in (profile.skills or [])]
    exp     = " ".join(
        f"{e.get('role','')} at {e.get('company','')} {e.get('years','')}yrs"
        for e in (profile.experience or [])
    )
    domains = " ".join(profile.domains or [])
    return (
        f"Skills: {' '.join(skills)}. "
        f"Experience: {exp}. "
        f"Domains: {domains}. "
        f"Seniority: {profile.seniority_level or ''}."
    )


def _job_to_text(job: Any) -> str:
    skills = " ".join(job.required_skills or [])
    stack  = " ".join(job.tech_stack or [])
    return (
        f"{job.title} at {job.company}. "
        f"Skills: {skills}. Tech: {stack}. "
        f"Domain: {job.domain or ''}. "
        f"Seniority: {job.seniority_level or ''}. "
        f"{(job.jd_text or '')[:400]}"
    )