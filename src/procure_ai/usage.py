from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class Usage:
    groq_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    serper_calls: int = 0
    pages_fetched: int = 0


_current: ContextVar[Usage | None] = ContextVar("usage", default=None)


def start_tracking() -> Usage:
    u = Usage()
    _current.set(u)
    return u


def record_groq(resp) -> None:
    u = _current.get()
    if u is None:
        return
    u.groq_calls += 1
    usage = getattr(resp, "usage", None)
    if usage is not None:
        u.prompt_tokens += getattr(usage, "prompt_tokens", 0) or 0
        u.completion_tokens += getattr(usage, "completion_tokens", 0) or 0


def record_serper() -> None:
    u = _current.get()
    if u is not None:
        u.serper_calls += 1


def record_page() -> None:
    u = _current.get()
    if u is not None:
        u.pages_fetched += 1