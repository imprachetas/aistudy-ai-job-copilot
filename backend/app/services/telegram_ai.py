"""
Sprint 3A — Telegram AI Chat Agent

Concept: When a user sends a non-command message (no / prefix), instead of
returning "Unknown command", we route it to this agent. The agent:

1. Loads conversation history from Redis (last 10 messages)
2. Builds a system prompt with the user's profile context
3. Calls the LLM with the message + a list of available tools
4. If LLM returns a tool_call → execute the tool → feed result back to LLM
5. LLM writes a natural response → send to Telegram

This is the ReAct pattern (Reason + Act):
  Think → Act (tool call) → Observe (tool result) → Think → Respond

Tools available to the LLM:
  list_jobs        — search/filter jobs
  get_job_detail   — full job info + score breakdown
  run_discovery    — trigger job discovery now
  apply_job        — start application pipeline for a job
  list_pending     — show pending approvals
  approve_app      — approve an application
  reject_app       — reject an application
  get_analytics    — pipeline stats
  update_config    — change automode settings
  get_profile      — user profile summary
"""

import json
import logging
from datetime import datetime, timezone

def _md_to_html(text: str) -> str:
    """Convert LLM markdown to Telegram HTML format."""
    import re
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    text = re.sub(r'\*(.+?)\*',       r'<i>\1</i>', text)
    text = re.sub(r'`([^`]+)`',         r'<code>\1</code>', text)
    text = re.sub(r'^#{1,3}\s+(.+)$',  r'<b>\1</b>', text, flags=re.MULTILINE)
    text = re.sub(r'^---+$',            '',            text, flags=re.MULTILINE)
    text = re.sub(r'\n{3,}',           '\n\n',      text)
    return text.strip()


logger = logging.getLogger(__name__)

# ── Tool definitions (given to the LLM) ───────────────────────────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_jobs",
            "description": "Search and list matched jobs. Use when user asks about jobs, wants to find opportunities, or asks what's available.",
            "parameters": {
                "type": "object",
                "properties": {
                    "min_score":  {"type": "integer", "description": "Minimum match score 0-100. Default 0."},
                    "location":   {"type": "string",  "description": "City filter e.g. Bangalore, Hyderabad, Mumbai, remote"},
                    "is_remote":  {"type": "boolean", "description": "Filter remote-only jobs"},
                    "keywords":   {"type": "string",  "description": "Search by keyword in title/company"},
                    "limit":      {"type": "integer", "description": "Number of results. Default 5, max 10."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_job_detail",
            "description": "Get full details for a specific job including score breakdown, missing skills, and why it matches.",
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string", "description": "The job ID (UUID)"},
                },
                "required": ["job_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_discovery",
            "description": "Trigger a job discovery scan right now. Use when user asks to search for new jobs, scan, or discover opportunities.",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {"type": "string", "description": "Comma-separated keywords. Leave empty to use profile skills."},
                    "location": {"type": "string", "description": "City to search in. Leave empty to use saved location."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "apply_job",
            "description": "Start the application pipeline for a specific job — customises resume, generates cover letter, drafts email. Use when user wants to apply to a job.",
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id":    {"type": "string",  "description": "The job ID to apply for"},
                    "job_title": {"type": "string",  "description": "Job title (for confirmation message)"},
                    "company":   {"type": "string",  "description": "Company name (for confirmation message)"},
                },
                "required": ["job_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_pending",
            "description": "List applications waiting for approval. Use when user asks about pending approvals, what needs review, or what's waiting.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "approve_app",
            "description": "Approve a pending application. This submits it via email.",
            "parameters": {
                "type": "object",
                "properties": {
                    "application_id": {"type": "string", "description": "Application ID to approve"},
                },
                "required": ["application_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reject_app",
            "description": "Reject and archive a pending application.",
            "parameters": {
                "type": "object",
                "properties": {
                    "application_id": {"type": "string", "description": "Application ID to reject"},
                    "reason": {"type": "string", "description": "Optional rejection reason"},
                },
                "required": ["application_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_analytics",
            "description": "Get pipeline analytics and stats. Use when user asks about progress, how things are going, success rate, or wants a summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "Number of days to look back. Default 7."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_config",
            "description": "Update automode settings like threshold, daily limit, location, or keywords.",
            "parameters": {
                "type": "object",
                "properties": {
                    "threshold":   {"type": "integer", "description": "Minimum match score to auto-draft (0-100)"},
                    "daily_limit": {"type": "integer", "description": "Max applications per day"},
                    "location":    {"type": "string",  "description": "Discovery location e.g. Bangalore"},
                    "keywords":    {"type": "string",  "description": "Comma-separated search keywords"},
                    "enabled":     {"type": "boolean", "description": "Enable or disable automode"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_profile",
            "description": "Get the user's professional profile summary — skills, experience, seniority.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


# ── Conversation history (Redis-backed) ───────────────────────────────────────

async def _get_history(chat_id: int) -> list:
    """Load last 10 messages from Redis."""
    try:
        from app.core.redis_client import get_redis
        r = await get_redis()
        key  = f"tg:chat_history:{chat_id}"
        data = await r.get(key)
        if data:
            return json.loads(data)[-10:]  # keep last 10
    except Exception as e:
        logger.debug(f"History read failed: {e}")
    return []


async def _save_history(chat_id: int, history: list) -> None:
    """Save conversation history to Redis (TTL 24h)."""
    try:
        from app.core.redis_client import get_redis
        r = await get_redis()
        key = f"tg:chat_history:{chat_id}"
        await r.setex(key, 86400, json.dumps(history[-20:]))
    except Exception as e:
        logger.debug(f"History save failed: {e}")


async def clear_history(chat_id: int) -> None:
    """Clear conversation history for a chat."""
    try:
        from app.core.redis_client import get_redis
        r = await get_redis()
        await r.delete(f"tg:chat_history:{chat_id}")
    except Exception:
        pass


# ── System prompt builder ──────────────────────────────────────────────────────

async def _build_system_prompt(user, db) -> str:
    """Build a context-rich system prompt with user's profile data."""
    profile_ctx = ""
    try:
        from sqlalchemy import select
        from app.models.user import Profile
        result = await db.execute(select(Profile).where(Profile.user_id == user.id))
        profile = result.scalar_one_or_none()
        if profile:
            skills_str = ", ".join(
                s.get("name", s) if isinstance(s, dict) else str(s)
                for s in (profile.skills or [])[:10]
            )
            profile_ctx = f"""
User profile:
- Name: {user.full_name or user.email}
- Seniority: {profile.seniority_level or 'senior'}
- Experience: {profile.experience_years or 9} years
- Top skills: {skills_str}
- Domains: {', '.join(profile.domains or ['BFSI', 'Fintech'])}
"""
    except Exception as e:
        logger.debug(f"Profile load failed: {e}")
        profile_ctx = f"\nUser: {user.full_name or user.email}\n"

    from app.services.automode import get_automode_config
    config = get_automode_config(user)

    return f"""You are an AI Job Copilot assistant. You help the user manage their autonomous job search.
{profile_ctx}
Current automode settings:
- Enabled: {config.get('enabled', False)}
- Threshold: {config.get('threshold', 75)}% match score
- Daily limit: {config.get('limit', 5)} applications/day
- Location: {config.get('location', 'Bangalore')}

You have access to tools to help the user. When the user asks about jobs, applications, or settings:
1. Call the appropriate tool with the right parameters
2. Use the tool result to give a helpful, concise response
3. Format responses cleanly for Telegram (use bold, emojis sparingly)
4. Keep responses under 300 words
5. If you just want to chat or answer a general question, do so directly without tools

FORMATTING RULES (mandatory):
- Use Telegram HTML tags only: <b>bold</b>, <i>italic</i>, <code>code</code>
- Never use markdown: no **bold**, no *italic*, no # headers, no --- dividers
- Job lists already include clickable links — just present the results clearly
  Tell users they can tap job titles to open the listing directly
- Keep responses concise — max 5 jobs at a time, max 300 words
- Use emojis sparingly: ✅ for success, ❌ for errors, 🔍 for jobs, 📊 for stats

Today: {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"""


# ── Tool executor ──────────────────────────────────────────────────────────────

async def _execute_tool(tool_name: str, args: dict, user, db) -> str:
    """Execute a tool call and return a string result for the LLM."""
    user_id = str(user.id)
    logger.info(f"[ai_chat] Tool call: {tool_name}({args})")

    try:
        if tool_name == "list_jobs":
            from app.models.user import Job, JobScore
            from sqlalchemy import select, desc, and_, or_
            conditions = [
                JobScore.user_id == user_id,
                JobScore.match_score >= args.get("min_score", 0),
            ]
            if args.get("is_remote"):
                conditions.append(Job.is_remote == True)
            # Location filter: soft match — don't filter if "bangalore" not in location
            # because many jobs have "India" or empty location
            loc = (args.get("location") or "").lower().strip()
            if loc and loc not in ("india", "remote", ""):
                conditions.append(
                    or_(
                        Job.location.ilike(f"%{loc}%"),
                        Job.location == None,      # include jobs with no location
                        Job.location == "",
                        Job.is_remote == True,
                    )
                )
            # Keywords: search title OR jd_text OR required_skills
            kw = (args.get("keywords") or "").strip()
            if kw:
                kw_parts = [k.strip() for k in kw.replace(",", " ").split() if len(k.strip()) > 2]
                kw_filters = []
                for k in kw_parts[:3]:  # check up to 3 keywords
                    kw_filters.extend([
                        Job.title.ilike(f"%{k}%"),
                        Job.jd_text.ilike(f"%{k}%"),
                        Job.jd_summary.ilike(f"%{k}%"),
                    ])
                if kw_filters:
                    conditions.append(or_(*kw_filters))

            q = (
                select(Job, JobScore.match_score)
                .join(JobScore, JobScore.job_id == Job.id)
                .where(and_(*conditions))
                .order_by(desc(JobScore.match_score))
                .limit(args.get("limit", 5))
            )
            result = await db.execute(q)
            rows = result.all()
            if not rows:
                # Try again with no keyword filter — just score threshold
                q2 = (
                    select(Job, JobScore.match_score)
                    .join(JobScore, JobScore.job_id == Job.id)
                    .where(and_(
                        JobScore.user_id == user_id,
                        JobScore.match_score >= max(0, args.get("min_score", 0) - 20),
                    ))
                    .order_by(desc(JobScore.match_score))
                    .limit(5)
                )
                result2 = await db.execute(q2)
                rows = result2.all()
                if not rows:
                    return "No scored jobs found. Try /scan to discover and score new jobs first."
                return (
                    f"No exact matches for those filters, but here are the top scored jobs:\n" +
                    "\n\n".join(
                        (f"{i+1}. " +
                         (f'<a href="{j.source_url}">{j.title}</a>' if j.source_url else f"<b>{j.title}</b>") +
                         f"\n   <b>{j.company}</b> | {j.location or 'India'}\n   🎯 {s:.0f}% | <code>{str(j.id)[:8]}</code>")
                        for i, (j, s) in enumerate(rows)
                    )
                )
            def fmt_job(i, j, s):
                link = f'<a href="{j.source_url}">{j.title}</a>' if j.source_url else f"<b>{j.title}</b>"
                line = (
                    f"{i+1}. {link}\n"
                    f"   <b>{j.company}</b> | {j.location or 'India'}\n"
                    f"   🎯 {s:.0f}% match | <code>{str(j.id)[:8]}</code>"
                )
                return line
            return f"Found {len(rows)} jobs:\n\n" + "\n\n".join(
                fmt_job(i, j, s) for i, (j, s) in enumerate(rows)
            )

        elif tool_name == "get_job_detail":
            from app.models.user import Job, JobScore
            from sqlalchemy import select, and_
            job_id_partial = args["job_id"]
            result = await db.execute(
                select(Job, JobScore).join(JobScore, JobScore.job_id == Job.id)
                .where(and_(
                    JobScore.user_id == user_id,
                    Job.id.cast(str).like(f"{job_id_partial}%"),
                )).limit(1)
            )
            row = result.first()
            if not row:
                return f"Job {job_id_partial} not found."
            j, s = row
            missing = ", ".join(s.missing_skills or []) or "none"
            link_line = f'Apply: <a href="{j.source_url}">{j.source_url[:50]}...</a>' if j.source_url else "No direct link available"
            return (
                f"<b>{j.title}</b>\n"
                f"Company: <b>{j.company}</b>\n"
                f"Location: {j.location or 'India'} | Remote: {j.is_remote}\n"
                f"Match: <b>{s.match_score:.0f}%</b>\n"
                f"Why: {s.why_match or 'Strong profile match'}\n"
                f"Missing: {missing}\n"
                f"{link_line}\n"
                f"ID: <code>{j.id}</code>"
            )

        elif tool_name == "run_discovery":
            from app.core.scheduler import job_discovery
            import asyncio
            asyncio.create_task(job_discovery())
            kw = args.get("keywords", "") or "profile skills"
            loc = args.get("location", "") or "saved location"
            return f"Discovery scan started. Searching for: {kw} in {loc}. Results in ~30 seconds."

        elif tool_name == "apply_job":
            job_id = args["job_id"]
            from app.agents.resume_customisation import ResumeCustomisationAgent
            from app.agents.cover_letter import CoverLetterAgent
            from app.agents.email_drafting import EmailDraftingAgent
            from app.models.user import ApplicationStatus

            resume  = await ResumeCustomisationAgent(db=db, user_id=user_id).run(job_id=job_id)
            await CoverLetterAgent(db=db, user_id=user_id).run(job_id=job_id, tone="professional")
            application = await EmailDraftingAgent(db=db, user_id=user_id).run(job_id=job_id)

            title   = args.get("job_title", "the job")
            company = args.get("company", "")
            return (
                f"Application drafted for {title}{' at ' + company if company else ''}.\n"
                f"- Resume: v{resume.version} (keywords injected)\n"
                f"- Cover letter: generated\n"
                f"- Email draft: ready\n"
                f"Application ID: {str(application.id)[:8]}\n"
                f"Use approve_app to submit or check Pending Approvals."
            )

        elif tool_name == "list_pending":
            from app.models.user import Application, ApplicationStatus, Job
            from sqlalchemy import select, and_
            result = await db.execute(
                select(Application, Job)
                .join(Job, Job.id == Application.job_id, isouter=True)
                .where(and_(
                    Application.user_id == user_id,
                    Application.status == ApplicationStatus.PENDING_APPROVAL,
                )).order_by(Application.approval_notified_at.desc()).limit(5)
            )
            rows = result.all()
            if not rows:
                return "No pending approvals right now."
            lines = [
                f"{i+1}. {j.title if j else 'Job'} @ {j.company if j else '?'} | ID: {str(a.id)[:8]}"
                for i, (a, j) in enumerate(rows)
            ]
            return f"{len(rows)} pending approval(s):\n" + "\n".join(lines)

        elif tool_name == "approve_app":
            from app.agents.approval_gate import ApprovalGateAgent
            agent = ApprovalGateAgent(db=db, user_id=user_id)
            await agent.approve(application_id=args["application_id"])
            return f"Application {args['application_id'][:8]} approved and submitted!"

        elif tool_name == "reject_app":
            from app.models.user import Application, ApplicationStatus
            from sqlalchemy import select
            result = await db.execute(
                select(Application).where(
                    Application.id.cast(str).like(f"{args['application_id']}%")
                ).limit(1)
            )
            app = result.scalar_one_or_none()
            if app:
                app.status = ApplicationStatus.ARCHIVED
                app.notes = args.get("reason", "Rejected via Telegram AI chat")
                await db.flush()
            return f"Application {args['application_id'][:8]} rejected and archived."

        elif tool_name == "get_analytics":
            from app.services.tracking_service import get_analytics_summary
            analytics = await get_analytics_summary(
                db=db, user_id=user_id,
                days=args.get("days", 7)
            )
            return (
                f"Last {args.get('days', 7)} days:\n"
                f"- Jobs discovered: {analytics.get('total_jobs_discovered', 0)}\n"
                f"- Applications sent: {analytics.get('total_applications', 0)}\n"
                f"- This week: {analytics.get('applications_this_week', 0)}\n"
                f"- Response rate: {analytics.get('response_rate', 0) * 100:.0f}%\n"
                f"- Avg match score: {analytics.get('avg_match_score', 0):.0f}%"
            )

        elif tool_name == "update_config":
            from app.services.automode import update_automode_config
            kwargs = {k: v for k, v in args.items() if v is not None}
            if "keywords" in kwargs and isinstance(kwargs["keywords"], str):
                kwargs["keywords"] = [k.strip() for k in kwargs["keywords"].split(",")]
            if "daily_limit" in kwargs:
                kwargs["limit"] = kwargs.pop("daily_limit")
            new_cfg = await update_automode_config(user, db, **kwargs)
            changes = ", ".join(f"{k}={v}" for k, v in kwargs.items())
            return f"Settings updated: {changes}\nNew config: threshold={new_cfg.get('threshold')}% limit={new_cfg.get('limit')}/day location={new_cfg.get('location')}"

        elif tool_name == "get_profile":
            from app.models.user import Profile
            from sqlalchemy import select
            result = await db.execute(select(Profile).where(Profile.user_id == user.id))
            profile = result.scalar_one_or_none()
            if not profile:
                return "No profile found. Upload your resume to get started."
            skills = [
                s.get("name", s) if isinstance(s, dict) else str(s)
                for s in (profile.skills or [])[:12]
            ]
            return (
                f"Profile: {user.full_name or user.email}\n"
                f"Seniority: {profile.seniority_level or 'senior'}\n"
                f"Experience: {profile.experience_years or '?'} years\n"
                f"Skills: {', '.join(skills)}\n"
                f"Domains: {', '.join(profile.domains or [])}"
            )

        else:
            return f"Unknown tool: {tool_name}"

    except Exception as e:
        logger.error(f"[ai_chat] Tool {tool_name} failed: {e}", exc_info=True)
        return f"Tool {tool_name} failed: {str(e)[:100]}"


# ── Main AI chat handler ───────────────────────────────────────────────────────

async def handle_ai_message(chat_id: int, user_text: str, user, db) -> str:
    """
    Main entry point. Called for any non-command message.

    Flow:
    1. Load conversation history
    2. Build system prompt with profile context
    3. Call LLM with tools
    4. If tool_call → execute tool → call LLM again with result
    5. Return final text response
    """
    logger.info(f"[ai_chat] User {user.id}: {user_text[:60]}")

    history = await _get_history(chat_id)
    system  = await _build_system_prompt(user, db)

    # Add user message to history
    history.append({"role": "user", "content": user_text})

    messages = [{"role": "system", "content": system}] + history

    try:
        import litellm
        from app.core.config import get_settings
        import os

        model = os.environ.get("LLM_MODEL", get_settings().LLM_MODEL)

        # First LLM call — may return tool_call or direct text
        response = await litellm.acompletion(
            model=model,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            max_tokens=500,
            temperature=0.3,
        )

        msg = response.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None) or []

        if tool_calls:
            # Execute all tool calls
            tool_results = []
            for tc in tool_calls:
                fn_name = tc.function.name
                try:
                    fn_args = json.loads(tc.function.arguments or "{}")
                except Exception:
                    fn_args = {}

                logger.info(f"[ai_chat] Executing tool: {fn_name}({fn_args})")
                result = await _execute_tool(fn_name, fn_args, user, db)
                tool_results.append({
                    "role":         "tool",
                    "tool_call_id": tc.id,
                    "content":      result,
                })

            # Second LLM call — synthesise tool results into natural response
            messages2 = messages + [
                {"role": "assistant", "tool_calls": [
                    {"id": tc.id, "type": "function",
                     "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in tool_calls
                ]},
            ] + tool_results

            response2 = await litellm.acompletion(
                model=model,
                messages=messages2,
                max_tokens=400,
                temperature=0.3,
            )
            final_text = response2.choices[0].message.content or "Done!"

        else:
            # LLM answered directly without tools
            final_text = msg.content or "I'm not sure how to help with that. Try asking about jobs, applications, or your pipeline stats."

        # Convert any markdown to HTML for Telegram
        final_text = _md_to_html(final_text)

        # Save updated history
        history.append({"role": "assistant", "content": final_text})
        await _save_history(chat_id, history)

        return final_text

    except Exception as e:
        logger.error(f"[ai_chat] LLM error: {e}", exc_info=True)
        return (
            "⚠️ AI chat is having trouble right now.\n\n"
            "Try a command instead:\n"
            "/jobs — see top matches\n"
            "/pending — pending approvals\n"
            "/scan — discover new jobs\n"
            "/help — all commands"
        )