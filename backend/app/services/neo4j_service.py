"""Neo4j graph service — skills, roles, companies, career paths."""

import logging
from neo4j import AsyncGraphDatabase
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

_driver = None


def get_driver():
    global _driver
    if _driver is None:
        _driver = AsyncGraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
    return _driver


async def close_driver():
    global _driver
    if _driver:
        await _driver.close()
        _driver = None


async def upsert_user_skills(user_id: str, skills: list[dict]) -> None:
    """Create/merge Skill nodes and connect to User."""
    async with get_driver().session() as session:
        await session.run(
            "MERGE (u:User {id: $user_id})",
            user_id=user_id,
        )
        for skill in skills:
            name = skill.get("name", "") if isinstance(skill, dict) else skill
            confidence = skill.get("confidence", 0.8) if isinstance(skill, dict) else 0.8
            await session.run(
                """
                MERGE (s:Skill {name: $name})
                WITH s
                MATCH (u:User {id: $user_id})
                MERGE (u)-[r:HAS_SKILL]->(s)
                SET r.confidence = $confidence
                """,
                name=name, user_id=user_id, confidence=confidence,
            )


async def upsert_job_skills(job_id: str, company: str, domain: str, required_skills: list[str]) -> None:
    """Create/merge Job, Company, Domain nodes and skill relationships."""
    async with get_driver().session() as session:
        await session.run(
            """
            MERGE (j:Job {id: $job_id})
            MERGE (c:Company {name: $company})
            MERGE (d:Domain {name: $domain})
            MERGE (j)-[:AT_COMPANY]->(c)
            MERGE (j)-[:IN_DOMAIN]->(d)
            """,
            job_id=job_id, company=company, domain=domain or "Unknown",
        )
        for skill in required_skills:
            await session.run(
                """
                MERGE (s:Skill {name: $skill})
                WITH s
                MATCH (j:Job {id: $job_id})
                MERGE (j)-[:REQUIRES_SKILL]->(s)
                """,
                skill=skill, job_id=job_id,
            )


async def get_user_skills_graph(user_id: str) -> dict:
    """Return the skill graph for a user as nodes + edges."""
    async with get_driver().session() as session:
        result = await session.run(
            """
            MATCH (u:User {id: $user_id})-[r:HAS_SKILL]->(s:Skill)
            OPTIONAL MATCH (s)<-[:REQUIRES_SKILL]-(j:Job)-[:AT_COMPANY]->(c:Company)
            RETURN s.name AS skill, r.confidence AS confidence,
                   collect(distinct c.name) AS companies,
                   collect(distinct j.id)[..5] AS job_ids
            """,
            user_id=user_id,
        )
        nodes = []
        edges = []
        records = await result.data()
        for row in records:
            nodes.append({
                "id": row["skill"],
                "label": row["skill"],
                "type": "skill",
                "confidence": row["confidence"],
            })
            for co in (row["companies"] or []):
                nodes.append({"id": co, "label": co, "type": "company"})
                edges.append({"from": row["skill"], "to": co, "label": "needed at"})
        # Deduplicate nodes
        seen = set()
        unique_nodes = []
        for n in nodes:
            if n["id"] not in seen:
                seen.add(n["id"])
                unique_nodes.append(n)
        return {"nodes": unique_nodes, "edges": edges}


async def get_skill_career_paths(skill: str) -> list[dict]:
    """Find roles that commonly require a given skill."""
    async with get_driver().session() as session:
        result = await session.run(
            """
            MATCH (s:Skill {name: $skill})<-[:REQUIRES_SKILL]-(j:Job)-[:AT_COMPANY]->(c:Company)
            RETURN j.id AS job_id, c.name AS company
            LIMIT 10
            """,
            skill=skill,
        )
        return await result.data()
