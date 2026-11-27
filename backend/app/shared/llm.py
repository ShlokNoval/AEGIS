import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
if _ENV_PATH.exists():
    load_dotenv(dotenv_path=_ENV_PATH, override=False)

# Prioritized live model pools verified against google.genai free-tier quotas
# Flash-lite models provide much higher daily free-tier RPD than standard flash (20 RPD).
DEFAULT_FAST_MODEL = "gemini-3.5-flash-lite"
DEFAULT_REASONING_MODEL = "gemini-3.5-flash"

FAST_MODEL_POOL = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite-preview",
    "gemini-flash-lite-latest",
    "gemini-2.5-flash",
    "gemini-3.5-flash",
    "gemini-flash-latest",
]

REASONING_MODEL_POOL = [
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite-preview",
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
    "gemma-4-31b-it",
]

_client = None
_client_key: Optional[str] = None
_model_cooldown_until: Dict[str, float] = {}
_last_llm_error: Optional[str] = None
_last_verified_at: float = 0.0
_last_verified_ok: Optional[bool] = None


def get_api_key() -> Optional[str]:
    """Retrieve Gemini API key from environment."""
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")) and _ENV_PATH.exists():
        load_dotenv(dotenv_path=_ENV_PATH, override=False)

    key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or os.getenv("VERTEX_API_KEY")
    )
    if key and (key.startswith("your-") or not key.strip()):
        return None
    return key.strip() if key else None


def is_configured() -> bool:
    """Returns True if a non-placeholder Gemini API key is configured."""
    return bool(get_api_key())


def _get_client():
    global _client, _client_key
    api_key = get_api_key()
    if not api_key:
        return None
    if _client is not None and _client_key == api_key:
        return _client
    try:
        from google import genai
        _client = genai.Client(api_key=api_key, http_options={"timeout": 30000})
        _client_key = api_key
        logger.info("AEGIS LLM: Initialized google.genai Client cleanly.")
        return _client
    except Exception as e:
        logger.error(f"AEGIS LLM: Failed to initialize google.genai Client: {e}")
        return None


def _candidate_models(preferred_model: Optional[str]) -> List[str]:
    """Build ordered list of live Gemini models skipping models currently in cooldown."""
    now = time.time()
    pm = (preferred_model or "").strip().lower()
    use_reasoning = any(k in pm for k in ("pro", "reason", "3.5-flash", "3-flash")) and "lite" not in pm
    base_pool = REASONING_MODEL_POOL if use_reasoning else FAST_MODEL_POOL

    ordered: List[str] = []
    if preferred_model and preferred_model.strip() not in ("gemini-1.5-pro", "gemini-1.5-flash", "gemini-pro-latest"):
        ordered.append(preferred_model.strip())
    for m in base_pool:
        if m not in ordered:
            ordered.append(m)

    available = [m for m in ordered if _model_cooldown_until.get(m, 0) <= now]
    return available if available else list(ordered)


def _sync_generate(
    prompt: str,
    model_name: str,
    temperature: float,
    system_instruction: Optional[str],
    response_mime_type: Optional[str],
    max_output_tokens: int,
) -> Tuple[Optional[str], Optional[str]]:
    global _last_llm_error, _last_verified_ok, _last_verified_at
    client = _get_client()
    if not client:
        _last_llm_error = "GEMINI_API_KEY is missing."
        return None, None

    from google.genai import types

    for candidate in _candidate_models(model_name):
        is_gemma = candidate.startswith("gemma-")
        config_kwargs: Dict[str, Any] = {
            "temperature": temperature,
            "top_p": 0.95,
            "max_output_tokens": max_output_tokens,
        }
        if system_instruction and not is_gemma:
            config_kwargs["system_instruction"] = system_instruction
        if response_mime_type and not is_gemma:
            config_kwargs["response_mime_type"] = response_mime_type

        effective_prompt = (
            f"{system_instruction}\n\n{prompt}" if (system_instruction and is_gemma) else prompt
        )
        config = types.GenerateContentConfig(**config_kwargs)

        try:
            response = client.models.generate_content(
                model=candidate,
                contents=effective_prompt,
                config=config,
            )
            text = (getattr(response, "text", None) or "").strip()
            if text:
                _last_llm_error = None
                _last_verified_ok = True
                _last_verified_at = time.time()
                return text, candidate
        except Exception as e:
            err_str = str(e)
            _last_llm_error = f"{candidate}: {err_str[:200]}"
            logger.warning(f"Gemini call failed for {candidate}: {err_str[:160]}")
            if "GenerateRequestsPerDay" in err_str or "404" in err_str:
                _model_cooldown_until[candidate] = time.time() + 3600
            elif "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "503" in err_str or "UNAVAILABLE" in err_str:
                _model_cooldown_until[candidate] = time.time() + 30
            elif "timeout" in err_str.lower() or "timed out" in err_str.lower():
                _model_cooldown_until[candidate] = time.time() + 30

    _last_verified_ok = False
    _last_verified_at = time.time()
    return None, None


async def generate_text_with_meta(
    prompt: str,
    model_name: str = DEFAULT_FAST_MODEL,
    temperature: float = 0.2,
    system_instruction: Optional[str] = None,
    response_mime_type: Optional[str] = None,
    max_output_tokens: int = 2048,
) -> Tuple[Optional[str], Optional[str]]:
    """Non-blocking Gemini generation returning (response_text, model_actually_used)."""
    if not is_configured():
        return None, None
    return await asyncio.to_thread(
        _sync_generate,
        prompt,
        model_name,
        temperature,
        system_instruction,
        response_mime_type,
        max_output_tokens,
    )


async def generate_text(
    prompt: str,
    model_name: str = DEFAULT_FAST_MODEL,
    temperature: float = 0.2,
    system_instruction: Optional[str] = None,
) -> Optional[str]:
    """Non-blocking Gemini text generation."""
    text, _ = await generate_text_with_meta(
        prompt=prompt,
        model_name=model_name,
        temperature=temperature,
        system_instruction=system_instruction,
    )
    return text


def _extract_json_payload(raw_text: str) -> Any:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"(\[.*\]|\{.*\})", text, flags=re.DOTALL)
        if match:
            return json.loads(match.group(1))
        raise


async def generate_json(
    prompt: str,
    model_name: str = DEFAULT_FAST_MODEL,
    temperature: float = 0.2,
    system_instruction: Optional[str] = None,
    max_output_tokens: int = 3500,
) -> Tuple[Optional[Any], Optional[str]]:
    """Request structured JSON directly from Gemini and parse cleanly."""
    text, used_model = await generate_text_with_meta(
        prompt=prompt,
        model_name=model_name,
        temperature=temperature,
        system_instruction=system_instruction,
        response_mime_type="application/json",
        max_output_tokens=max_output_tokens,
    )
    if not text:
        return None, used_model
    try:
        return _extract_json_payload(text), used_model
    except Exception as e:
        logger.warning(f"Failed parsing Gemini JSON output from {used_model}: {e}")
        return None, used_model


def get_active_model_names() -> Dict[str, str]:
    """Return active non-exhausted Gemini models for each pipeline role."""
    fast = _candidate_models(DEFAULT_FAST_MODEL)[0]
    reasoning = _candidate_models(DEFAULT_REASONING_MODEL)[0]
    return {
        "recon": fast,
        "financial": fast,
        "geopolitical": fast,
        "devils_advocate": reasoning,
        "synthesis": reasoning,
    }


def get_llm_status() -> Dict[str, Any]:
    return {
        "configured": is_configured(),
        "verified_ok": _last_verified_ok,
        "last_error": _last_llm_error,
        "models": get_active_model_names(),
    }
