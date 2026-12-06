import hashlib
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv

# the LangSmith SDK reads os.environ, not our settings object
load_dotenv()

from langsmith import Client, traceable

from procure_ai.config import settings

log = logging.getLogger("procure.observability")

PHONE_RE = re.compile(r"(?:\+91[\s-]?|0)?[6-9]\d{9}")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
MAX_TEXT = 1500  # long page text is cut before it leaves our servers


def _clean_str(s: str) -> str:
    s = PHONE_RE.sub("[phone]", s)
    s = EMAIL_RE.sub("[email]", s)
    if len(s) > MAX_TEXT:
        s = s[:MAX_TEXT] + f"...[cut {len(s) - MAX_TEXT} chars]"
    return s


def redact(obj: Any) -> Any:
    """Mask phones/emails and shorten long text, recursively."""
    if isinstance(obj, str):
        return _clean_str(obj)
    if isinstance(obj, dict):
        return {k: redact(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(v) for v in obj]
    return obj


_client: Client | None = None
if os.getenv("LANGSMITH_API_KEY") and os.getenv("LANGSMITH_TRACING", "").lower() == "true":
    _client = Client(hide_inputs=redact, hide_outputs=redact)


def traced(**kwargs):
    """traceable with our redacting client. Does nothing when tracing is off."""
    if _client is not None:
        kwargs["client"] = _client
    return traceable(**kwargs)


def flush() -> None:
    """Send pending traces now. Call at the end of a worker job."""
    if _client is not None:
        try:
            _client.flush()
        except Exception as e:  # noqa: BLE001 - tracing must never break a job
            log.warning("langsmith flush failed: %s", type(e).__name__)


def user_tag(user_id: str) -> str:
    """A short hash, so traces never carry the real user id or email."""
    return hashlib.sha256(user_id.encode()).hexdigest()[:10]


def _llm_inputs(inputs: dict) -> dict:
    inputs = inputs.get("kwargs", inputs)
    return {
        "messages": inputs.get("messages"),
        "model": inputs.get("model"),
        "temperature": inputs.get("temperature"),
    }


def _llm_outputs(resp: Any) -> dict:
    try:
        obj: Any = resp["output"] if isinstance(resp, dict) and "output" in resp else resp
        usage = getattr(obj, "usage", None)
        return {
            "choices": [
                {"message": {"role": "assistant", "content": obj.choices[0].message.content}}
            ],
            "usage_metadata": {
                "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
                "total_tokens": getattr(usage, "total_tokens", 0) or 0,
            },
        }
    except Exception:  # noqa: BLE001
        return {"output": "unreadable response"}

def instrument(client):
    """Make every Groq chat call show up as an LLM run (tokens, latency, errors)."""
    original = client.chat.completions.create

    @traced(
        run_type="llm",
        name="groq.chat",
        metadata={"ls_provider": "groq", "ls_model_name": settings.groq_model},
        process_inputs=_llm_inputs,
        process_outputs=_llm_outputs,
    )
    def create(**kwargs):
        return original(**kwargs)

    client.chat.completions.create = create  # type: ignore[method-assign]
    return client