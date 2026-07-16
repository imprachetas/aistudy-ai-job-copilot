"""
LangGraph State Schema — Sprint 1A

Concept: In LangGraph, every node in the graph reads from and writes to
a shared State object. Think of it as a "whiteboard" that all agents can
see and update. When a node completes, it returns a dict of fields to
update on the state — LangGraph merges these automatically.

The State is also what gets checkpointed to the database. If the server
restarts mid-pipeline, LangGraph reloads the last checkpoint and resumes
from the last completed node — not from scratch.

TypedDict vs dataclass: We use TypedDict so LangGraph can serialize it
to JSON for checkpointing. Each field has a "reducer" — a function that
determines how updates are merged. The default reducer replaces the value.
We use operator.add for lists so multiple nodes can append to the same list.
"""

import operator
from typing import Annotated, Any
from typing_extensions import TypedDict


class PipelineState(TypedDict):
    """
    The complete state of one pipeline run.

    Annotated[list, operator.add] means: when a node returns
    {"jobs_discovered": [new_jobs]}, LangGraph appends new_jobs
    to the existing list instead of replacing it.
    This allows parallel nodes to safely add their results.
    """

    # ── Identity ──────────────────────────────────────────────────────────────
    user_id:     str           # which user this pipeline run is for
    run_id:      str           # unique ID for this pipeline execution
    started_at:  str           # ISO timestamp when run started

    # ── Discovery (Agent 4) ───────────────────────────────────────────────────
    keywords:    list[str]     # search keywords e.g. ["Java", "Spring Boot"]
    location:    str           # e.g. "Bangalore"
    sources:     list[str]     # e.g. ["naukri", "linkedin"]

    # Use operator.add so multiple source adapters can append concurrently
    jobs_discovered: Annotated[list[dict], operator.add]

    # ── Scoring (Agent 5) ─────────────────────────────────────────────────────
    jobs_scored: Annotated[list[dict], operator.add]  # [{job_id, score, ...}]

    # ── Ranking (Agent 6) ─────────────────────────────────────────────────────
    jobs_ranked:   list[dict]   # sorted by rank_score descending
    threshold:     float        # min score to proceed to application pipeline

    # ── High-match jobs that passed the threshold filter ──────────────────────
    high_matches:  Annotated[list[dict], operator.add]

    # ── Application pipeline (Agents 7-11) ───────────────────────────────────
    applications_drafted:  Annotated[list[dict], operator.add]
    applications_approved: Annotated[list[str],  operator.add]  # application IDs
    applications_rejected: Annotated[list[str],  operator.add]

    # ── Error tracking ────────────────────────────────────────────────────────
    errors: Annotated[list[dict], operator.add]  # [{node, error, job_id}]

    # ── Pipeline control ──────────────────────────────────────────────────────
    daily_limit:      int    # max applications today
    daily_count:      int    # applications already sent today
    current_node:     str    # which node is currently executing (for monitoring)
    completed_nodes:  Annotated[list[str], operator.add]

    # ── Output / result ───────────────────────────────────────────────────────
    summary: dict            # final summary returned to caller