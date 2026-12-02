import hashlib
import json
import logging
from typing import Any

from redis import Redis
from redis.exceptions import RedisError

from procure_ai.config import settings

log = logging.getLogger("procure.cache")

_redis = Redis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2)


def _key(namespace: str, raw: str) -> str:
    return f"cache:{namespace}:" + hashlib.sha256(raw.encode()).hexdigest()[:40]


def get_json(namespace: str, raw: str) -> Any | None:
    """Return the cached value, or None. If Redis is down, behave as a cache miss."""
    try:
        val = _redis.get(_key(namespace, raw))
        return json.loads(val) if val is not None else None
    except (RedisError, ValueError) as e:
        log.warning("cache read failed: %s", type(e).__name__)
        return None


def set_json(namespace: str, raw: str, value: Any, ttl_seconds: int) -> None:
    if ttl_seconds <= 0:
        return
    try:
        _redis.set(_key(namespace, raw), json.dumps(value), ex=ttl_seconds)
    except (RedisError, TypeError, ValueError) as e:
        log.warning("cache write failed: %s", type(e).__name__)