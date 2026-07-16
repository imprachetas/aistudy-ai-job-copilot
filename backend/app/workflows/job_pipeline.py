import os
"""
Sprint 1A — LangGraph Job Pipeline

Concept: This file defines the complete agentic pipeline as a LangGraph
StateGraph. Each agent becomes a "node" — a function that reads from
state, does its work, and returns updates to merge back into state.

Nodes are connected by "edges" — either unconditional (always go to next)
or conditional (go to different nodes based on state values).

The key insight: LangGraph is NOT a framework that replaces your agents.
It's an ORCHESTRATOR that:
1. Calls your agents in the right order
2. Passes state between them
3. Handles retries and errors
4. Checkpoints progress to DB
5. Supports parallel execution
6. Manages human-in-the-loop interrupts

Graph structure:
    discover_jobs
         │
    score_jobs (parallel: all unscored jobs at once)
         │
    rank_jobs
         │
    filter_by_threshold
         │
    ┌────┴──────────────┐
  high match          low match
    │                    │
  process_job          skip_job
    │
  [customise_resume → cover_letter → draft_email → request_approval]
         │
    [HUMAN INTERRUPT — wait for Telegram]
         │
    ┌────┴────┐
  approved  rejected
    │          │
  submit    archive
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Literal

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from app.workflows.state import PipelineState

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# NODE IMPLEMENTATIONS
# Each node is an async function:
#   Input:  PipelineState  (read any field you need)
#   Output: dict           (only the fields you want to update)
# ═══════════════════════════════════════════════════════════════════════════════

async def node_discover_jobs(state: PipelineState) -> dict:
    """
    Node 1: Job Discovery (Agent 4)

    Runs all configured source adapters in parallel using asyncio.gather.
    Each adapter returns a list of job dicts.
    We aggregate all results and deduplicate by content_hash.

    Concept: asyncio.gather runs all adapters concurrently — Naukri,
    LinkedIn, Indeed, Wellfound all scrape simultaneously, not sequentially.
    This cuts discovery time from ~60s to ~15s.
    """
    logger.info("─" * 40)
    logger.info(f"[LangGraph Node 1/6] DISCOVER JOBS")
    logger.info(f"  user : {state['user_id']}")
    logger.info(f"  sources  : {state.get('sources', [])}")
    logger.info(f"  keywords : {state.get('keywords', [])}")
    logger.info("─" * 40)

    from app.adapters.base import get_all_adapters
    import asyncio

    sources  = state.get("sources",  ["naukri", "linkedin"])
    keywords = state.get("keywords", ["Java", "Spring Boot"])
    location = state.get("location", "Bangalore")
    adapters = get_all_adapters(sources)

    # Run all adapters in parallel
    tasks   = [a.fetch(keywords=keywords, location=location, max_results=20) for a in adapters]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    discovered = []
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            logger.warning(f"[graph:discover] Adapter {adapters[i].source_name} failed: {result}")
        else:
            discovered.extend(result)
            logger.info(f"[graph:discover] {adapters[i].source_name}: {len(result)} jobs")

    logger.info(f"[graph:discover] Total: {len(discovered)} jobs from {len(sources)} sources")

    return {
        "jobs_discovered": discovered,
        "completed_nodes": ["discover_jobs"],
        "current_node":    "score_jobs",
    }


async def node_score_jobs(state: PipelineState, db=None) -> dict:
    """
    Node 2: Job Scoring (Agent 5)

    Saves discovered jobs to DB, then scores all unscored jobs
    against the user's profile using the 8-factor weighted model.

    Concept: The scoring happens in the DB context — each job gets a
    JobScore record with individual factor scores. The match_score is
    the weighted sum: skills(30%) + experience(20%) + domain(15%) + ...
    """
    logger.info("─" * 40)
    logger.info(f"[LangGraph Node 2/6] SCORE JOBS")
    logger.info(f"  jobs to score : {len(state.get('jobs_discovered', []))}")
    logger.info("─" * 40)

    if not db:
        logger.warning("[graph:score] No DB session — skipping")
        return {"completed_nodes": ["score_jobs"], "current_node": "rank_jobs"}

    from app.agents.job_discovery import JobDiscoveryAgent
    from app.agents.job_matching  import JobMatchingAgent

    user_id      = state["user_id"]
    disc_agent   = JobDiscoveryAgent(db=db, user_id=user_id)
    match_agent  = JobMatchingAgent(db=db,  user_id=user_id)

    # Save all discovered jobs to DB
    saved = 0
    for job_data in state.get("jobs_discovered", []):
        result = await disc_agent._save_job(job_data)
        if result:
            saved += 1

    logger.info(f"[graph:score] Saved {saved} new jobs to DB")

    # Score all unscored jobs
    scored_count = await match_agent.score_all_pending()
    logger.info(f"[graph:score] Scored {scored_count} jobs")

    # Read scores back from DB for the state
    from sqlalchemy import select, desc
    from app.models.user import Job, JobScore

    result = await db.execute(
        select(Job, JobScore.match_score, JobScore.why_match, JobScore.missing_skills)
        .join(JobScore, JobScore.job_id == Job.id)
        .where(JobScore.user_id == user_id)
        .order_by(desc(JobScore.match_score))
        .limit(50)
    )
    rows = result.all()

    scored = [
        {
            "job_id":        str(job.id),
            "title":         job.title,
            "company":       job.company,
            "location":      job.location,
            "score":         score,
            "why_match":     why,
            "missing_skills": missing or [],
        }
        for job, score, why, missing in rows
    ]

    return {
        "jobs_scored":     scored,
        "completed_nodes": ["score_jobs"],
        "current_node":    "rank_jobs",
    }


async def node_rank_jobs(state: PipelineState, db=None) -> dict:
    """
    Node 3: Job Ranking (Agent 6)

    Sorts scored jobs by rank_score = match_score × recency_factor.
    Recent jobs (< 24h) get a small boost.

    Concept: Recency decay prevents old jobs from dominating the list
    even if they score high. A 95% match from 30 days ago is less
    valuable than an 85% match from today.
    """
    logger.info("─" * 40)
    logger.info(f"[LangGraph Node 3/6] RANK JOBS")
    logger.info(f"  jobs to rank : {len(state.get('jobs_scored', []))}")
    logger.info("─" * 40)

    if db:
        from app.agents.job_ranking import JobRankingAgent
        rank_agent = JobRankingAgent(db=db, user_id=state["user_id"])
        await rank_agent.run()

    # Sort by score for the state (DB has official ranks)
    ranked = sorted(
        state.get("jobs_scored", []),
        key=lambda j: j.get("score", 0),
        reverse=True,
    )

    logger.info(f"[graph:rank] Ranked {len(ranked)} jobs")

    return {
        "jobs_ranked":     ranked,
        "completed_nodes": ["rank_jobs"],
        "current_node":    "filter_threshold",
    }


async def node_filter_threshold(state: PipelineState) -> dict:
    """
    Node 4: Filter by threshold (conditional routing node)

    Separates jobs into high-match (→ application pipeline)
    and low-match (→ skip). Also enforces daily limit.

    Concept: This node doesn't do heavy work — it just decides
    which jobs proceed to the expensive LLM pipeline (resume
    customisation, cover letter, email draft). We don't want to
    waste LLM tokens on 40% matches.
    """
    threshold   = state.get("threshold", 75.0)
    daily_limit = state.get("daily_limit", 5)
    daily_count = state.get("daily_count", 0)
    remaining   = max(0, daily_limit - daily_count)

    ranked      = state.get("jobs_ranked", [])
    high        = [j for j in ranked if j.get("score", 0) >= threshold]
    high        = high[:remaining]   # respect daily limit

    logger.info("─" * 40)
    logger.info(f"[LangGraph Node 4/6] FILTER BY THRESHOLD")
    logger.info(f"  threshold      : {threshold}%")
    logger.info(f"  total ranked   : {len(ranked)}")
    logger.info(f"  qualifying     : {len(high)}")
    logger.info(f"  daily remaining: {remaining}")
    logger.info(f"  → routing to  : {'process_application' if high else 'build_summary (skip)'}")
    logger.info("─" * 40)

    return {
        "high_matches":    high,
        "completed_nodes": ["filter_threshold"],
        "current_node":    "process_applications" if high else "END",
    }


async def node_process_application(state: PipelineState, db=None) -> dict:
    """
    Node 5: Application pipeline for ONE high-match job
    (Agents 7 → 8 → 10 → 11)

    This node runs for EACH high-match job. LangGraph can fan out —
    run this node in parallel for multiple jobs. Each invocation
    processes one job through the full application chain.

    Concept: This is where LLM tokens get spent. We customise the
    resume (Agent 7), generate a tailored cover letter (Agent 8),
    draft the application email (Agent 10), then send a Telegram
    approval request (Agent 11 — the human interrupt point).
    """
    logger.info("─" * 40)
    logger.info(f"[LangGraph Node 5/6] PROCESS APPLICATIONS")
    logger.info(f"  high matches : {len(state.get('high_matches', []))}")
    logger.info("─" * 40)
    if not db or not state.get("high_matches"):
        logger.info("[LangGraph Node 5/6] Skipping — no high matches or no DB")
        return {"completed_nodes": ["process_application"]}

    user_id = state["user_id"]
    drafted = []
    errors  = []

    for job_info in state["high_matches"]:
        job_id = job_info.get("job_id")
        if not job_id:
            continue

        logger.info(
            f"[graph:apply] Processing {job_info.get('title')} @ "
            f"{job_info.get('company')} (score={job_info.get('score'):.0f}%)"
        )

        # Read pipeline step toggles from environment / config
        from app.core.config import get_settings as _gs
        _s = _gs()
        do_resume   = os.environ.get("PIPELINE_CUSTOMISE_RESUME",   str(_s.PIPELINE_CUSTOMISE_RESUME)).lower()   != "false"
        do_cover    = os.environ.get("PIPELINE_COVER_LETTER",       str(_s.PIPELINE_COVER_LETTER)).lower()       != "false"
        do_outreach = os.environ.get("PIPELINE_RECRUITER_OUTREACH", str(_s.PIPELINE_RECRUITER_OUTREACH)).lower() != "false"
        do_email    = os.environ.get("PIPELINE_DRAFT_EMAIL",        str(_s.PIPELINE_DRAFT_EMAIL)).lower()        != "false"

        logger.info(
            f"[graph:apply] Steps: resume={do_resume} cover={do_cover} "
            f"outreach={do_outreach} email={do_email}"
        )

        try:
            # Agent 7: Customise resume (optional)
            if do_resume:
                from app.agents.resume_customisation import ResumeCustomisationAgent
                resume = await ResumeCustomisationAgent(db=db, user_id=user_id).run(job_id=job_id)
                logger.info(f"[graph:apply] Agent 7: Resume customised v{resume.version}")
            else:
                logger.info("[graph:apply] Agent 7: Skipped (customise_resume=OFF)")

            # Agent 8: Cover letter (optional)
            if do_cover:
                from app.agents.cover_letter import CoverLetterAgent
                cl = await CoverLetterAgent(db=db, user_id=user_id).run(job_id=job_id, tone="professional")
                logger.info(f"[graph:apply] Agent 8: Cover letter generated")
            else:
                logger.info("[graph:apply] Agent 8: Skipped (cover_letter=OFF)")

            # Agent 10: Email draft (optional but recommended)
            if do_email:
                from app.agents.email_drafting import EmailDraftingAgent
                application = await EmailDraftingAgent(db=db, user_id=user_id).run(job_id=job_id)
            else:
                # Create a minimal application record even without full email draft
                from app.agents.email_drafting import EmailDraftingAgent
                application = await EmailDraftingAgent(db=db, user_id=user_id).run(
                    job_id=job_id, minimal=True
                )
                logger.info("[graph:apply] Agent 10: Minimal draft (draft_email=OFF)")

            # Agent 11: Send Telegram approval (human interrupt)
            from app.services.automode import _get_pref
            from app.models.user import User, ApplicationStatus
            from sqlalchemy import select

            user_r = await db.execute(select(User).where(User.id == user_id))
            user   = user_r.scalar_one_or_none()
            chat_id = _get_pref(user, "telegram_chat_id") if user else None

            if chat_id:
                from app.services.telegram import notify_approval_ready
                await notify_approval_ready(
                    chat_id=chat_id,
                    application={
                        "id":            str(application.id),
                        "email_subject": application.email_subject or f"Re: {job_info.get('title')}",
                    },
                    job={
                        "title":    job_info.get("title", ""),
                        "company":  job_info.get("company", ""),
                        "location": job_info.get("location", ""),
                        "score":    job_info.get("score", 0),
                    },
                )
                application.status               = ApplicationStatus.PENDING_APPROVAL
                application.approval_notified_at = datetime.now(timezone.utc)
                await db.flush()

            drafted.append({
                "application_id": str(application.id),
                "job_id":         job_id,
                "job_title":      job_info.get("title"),
                "company":        job_info.get("company"),
                "score":          job_info.get("score"),
                "notified":       bool(chat_id),
            })
            logger.info(f"[graph:apply] Done: application {application.id}")

        except Exception as e:
            logger.error(f"[graph:apply] Failed for job {job_id}: {e}", exc_info=True)
            errors.append({"node": "process_application", "job_id": job_id, "error": str(e)})

    return {
        "applications_drafted": drafted,
        "errors":               errors,
        "completed_nodes":      ["process_application"],
        "current_node":         "END",
    }


async def node_build_summary(state: PipelineState) -> dict:
    """
    Final node: Build a summary of what the pipeline accomplished.
    This is returned to the caller and logged.
    """
    summary = {
        "jobs_discovered":     len(state.get("jobs_discovered", [])),
        "jobs_scored":         len(state.get("jobs_scored", [])),
        "high_matches":        len(state.get("high_matches", [])),
        "applications_drafted": len(state.get("applications_drafted", [])),
        "errors":              len(state.get("errors", [])),
        "completed_nodes":     state.get("completed_nodes", []),
        "finished_at":         datetime.now(timezone.utc).isoformat(),
    }
    logger.info("─" * 40)
    logger.info(f"[LangGraph Node 6/6] BUILD SUMMARY")
    logger.info(f"  result : {summary}")
    logger.info("─" * 40)
    return {"build_summary": summary, "completed_nodes": ["build_summary"]}


# ═══════════════════════════════════════════════════════════════════════════════
# CONDITIONAL EDGE FUNCTIONS
# These functions look at the current state and return the name of
# the next node to execute. This is how LangGraph makes decisions.
# ═══════════════════════════════════════════════════════════════════════════════

def route_after_filter(state: PipelineState) -> Literal["process_application", "build_summary"]:
    """
    After filtering by threshold:
    - If there are high-match jobs → go to application pipeline
    - If no high matches → skip to summary
    """
    if state.get("high_matches"):
        return "process_application"
    return "build_summary"


# ═══════════════════════════════════════════════════════════════════════════════
# GRAPH CONSTRUCTION
# This is where we wire all nodes together into a directed graph.
# ═══════════════════════════════════════════════════════════════════════════════

def build_pipeline_graph(db=None):
    """
    Build and compile the LangGraph pipeline.

    Concept: StateGraph is the builder. We add nodes (functions) and
    edges (connections). compile() validates the graph and returns
    a runnable object.

    The MemorySaver checkpointer stores state in memory.
    For production, swap with SqliteSaver or PostgresSaver
    to persist state across server restarts.
    """

    # Create the graph builder with our state schema
    graph = StateGraph(PipelineState)

    # ── Add nodes ─────────────────────────────────────────────────────────────
    # Each node is an async function that receives state and returns updates

    # LangGraph requires proper async callables — lambda breaks coroutine handling.
    # We create inner async functions that close over the db session.
    async def _score(s: PipelineState):
        return await node_score_jobs(s, db)

    async def _rank(s: PipelineState):
        return await node_rank_jobs(s, db)

    async def _apply(s: PipelineState):
        return await node_process_application(s, db)

    graph.add_node("discover_jobs",       node_discover_jobs)
    graph.add_node("score_jobs",          _score)
    graph.add_node("rank_jobs",           _rank)
    graph.add_node("filter_threshold",    node_filter_threshold)
    graph.add_node("process_application", _apply)
    graph.add_node("build_summary",       node_build_summary)

    # ── Add edges ─────────────────────────────────────────────────────────────
    # Unconditional edges: always go from A to B
    graph.add_edge(START,                "discover_jobs")
    graph.add_edge("discover_jobs",      "score_jobs")
    graph.add_edge("score_jobs",         "rank_jobs")
    graph.add_edge("rank_jobs",          "filter_threshold")
    graph.add_edge("process_application","build_summary")
    graph.add_edge("build_summary",            END)

    # Conditional edge: route_after_filter() decides where to go
    graph.add_conditional_edges(
        "filter_threshold",
        route_after_filter,
        {
            "process_application": "process_application",
            "build_summary":             "build_summary",
        }
    )

    # ── Compile with checkpointing ─────────────────────────────────────────────
    # MemorySaver: stores checkpoints in memory (lost on restart)
    # For production: use langgraph.checkpoint.sqlite.SqliteSaver
    checkpointer = MemorySaver()

    return graph.compile(checkpointer=checkpointer)


# ── Singleton compiled graph ───────────────────────────────────────────────────
_graph = None

def get_pipeline_graph(db=None):
    """Get or create the compiled pipeline graph."""
    global _graph
    if _graph is None:
        _graph = build_pipeline_graph(db=db)
    return _graph


# ═══════════════════════════════════════════════════════════════════════════════
# PUBLIC API — called by automode and scheduler
# ═══════════════════════════════════════════════════════════════════════════════

async def run_pipeline(
    user_id:   str,
    keywords:  list[str],
    location:  str,
    sources:   list[str],
    threshold: float = 75.0,
    daily_limit: int = 5,
    daily_count: int = 0,
    db=None,
) -> dict:
    """
    Run the complete job pipeline for a user via LangGraph.

    This replaces the old sequential function calls in automode.py.
    LangGraph handles:
    - State passing between nodes
    - Checkpointing after each node
    - Conditional routing (high match vs low match)
    - Error isolation (one job failing doesn't stop others)

    Returns the final summary dict from node_build_summary.
    """
    run_id  = str(uuid.uuid4())[:8]
    thread  = {"configurable": {"thread_id": f"{user_id}:{run_id}"}}

    # Initial state — the "input" to the graph
    initial_state: PipelineState = {
        "user_id":     user_id,
        "run_id":      run_id,
        "started_at":  datetime.now(timezone.utc).isoformat(),
        "keywords":    keywords,
        "location":    location,
        "sources":     sources,
        "threshold":   threshold,
        "daily_limit": daily_limit,
        "daily_count": daily_count,

        # Lists start empty — nodes will populate them
        "jobs_discovered":      [],
        "jobs_scored":          [],
        "jobs_ranked":          [],
        "high_matches":         [],
        "applications_drafted": [],
        "applications_approved":[],
        "applications_rejected":[],
        "errors":               [],
        "completed_nodes":      [],
        "current_node":         "discover_jobs",
        "build_summary":              {},
    }

    logger.info(
        f"[pipeline] Starting run {run_id} for user {user_id} | "
        f"threshold={threshold}% | limit={daily_limit}/day | "
        f"keywords={keywords} | location={location}"
    )

    try:
        graph  = get_pipeline_graph(db=db)
        # ainvoke runs the full graph asynchronously
        result = await graph.ainvoke(initial_state, config=thread)

        summary = result.get("build_summary", {})
        logger.info(f"[pipeline] Run {run_id} complete: {summary}")
        return summary

    except Exception as e:
        logger.error(f"[pipeline] Run {run_id} failed: {e}", exc_info=True)
        return {
            "error":   str(e),
            "run_id":  run_id,
            "user_id": user_id,
        }