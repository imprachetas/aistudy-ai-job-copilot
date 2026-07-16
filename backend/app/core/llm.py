"""
Universal LLM router via LiteLLM.
Swap provider by changing LLM_MODEL in .env — zero agent code changes needed.
"""

import logging
import os
import re
from typing import Any

import litellm
from litellm import acompletion

logger = logging.getLogger(__name__)

litellm.telemetry  = False
litellm.drop_params = True


def _get_settings():
    """Get settings fresh each call to avoid lru_cache stale reads."""
    from app.core.config import get_settings
    return get_settings()


def _inject_api_keys() -> None:
    """Push API keys from settings into os.environ so LiteLLM finds them."""
    s = _get_settings()
    key_map = {
        "OPENAI_API_KEY":    s.OPENAI_API_KEY,
        "GEMINI_API_KEY":    s.GEMINI_API_KEY,
        "ANTHROPIC_API_KEY": s.ANTHROPIC_API_KEY,
        "DEEPSEEK_API_KEY":  s.DEEPSEEK_API_KEY,
        "GROQ_API_KEY":      s.GROQ_API_KEY,
        "MINIMAX_API_KEY":   s.MINIMAX_API_KEY,
        "COHERE_API_KEY":    s.COHERE_API_KEY,
    }
    for k, v in key_map.items():
        if v and v.strip():
            os.environ[k] = v.strip()
            logger.debug(f"Injected {k}")


# Inject on module load
_inject_api_keys()


def resolve_model(agent: str | None = None) -> str:
    s = _get_settings()
    agent_map = {
        "resume":       s.LLM_MODEL_RESUME,
        "cover_letter": s.LLM_MODEL_COVER_LETTER,
        "matching":     s.LLM_MODEL_MATCHING,
        "interview":    s.LLM_MODEL_INTERVIEW,
    }
    if agent and agent_map.get(agent):
        return agent_map[agent]
    return s.LLM_MODEL


def _build_kwargs(model: str) -> dict:
    """
    For Ollama models, set api_base to the Docker container name
    (not localhost — the API container can't reach localhost:11434).
    """
    extra = {}
    if model.startswith("ollama/") or model.startswith("ollama_chat/"):
        # Inside Docker, Ollama runs as service 'ollama', not localhost
        extra["api_base"] = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434")
    return extra


async def complete(
    messages: list[dict],
    agent: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 2048,
    json_mode: bool = False,
    **kwargs: Any,
) -> str:
    model = resolve_model(agent)
    logger.info(f"LLM call: model={model} agent={agent} tokens={max_tokens}")

    extra = _build_kwargs(model)
    if json_mode:
        # json_object mode only supported by OpenAI-compatible APIs
        if "openai" in model or "gpt" in model or "groq" in model or "deepseek" in model:
            extra["response_format"] = {"type": "json_object"}

    try:
        response = await acompletion(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **extra,
            **kwargs,
        )
        content = response.choices[0].message.content
        logger.info(f"LLM response: {len(content)} chars")
        return content
    except Exception as e:
        logger.error(f"LLM call failed [{model}]: {type(e).__name__}: {e}")
        raise


# ── Convenience message builders ──────────────────────────────────────────────

def system(content: str) -> dict:
    return {"role": "system", "content": content}

def user(content: str) -> dict:
    return {"role": "user", "content": content}

def assistant(content: str) -> dict:
    return {"role": "assistant", "content": content}