import logging

from redis import Redis
from redis.exceptions import RedisError

from procure_ai.config import settings

log = logging.getLogger("procure.ratelimit")

_redis = Redis.from_url(
    settings.redis_url, socket_timeout=2, socket_connect_timeout=2
)


def hit(key: str, window_seconds: int) -> int:
    """Count one event in a fixed window and return the new count.

    If Redis is down this returns 0 (fail open) so logins keep working.
    """
    try:
        pipe = _redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)  # set the window only once
        count, _ = pipe.execute()
        return int(count)
    except RedisError as e:
        log.warning("rate limiter unavailable: %s", type(e).__name__)
        return 0


def current(key: str) -> int:
    try:
        return int(_redis.get(key) or 0)
    except RedisError:
        return 0


def seconds_left(key: str) -> int:
    try:
        ttl = _redis.ttl(key)
        return max(int(ttl), 1)
    except RedisError:
        return 60


def clear(key: str) -> None:
    try:
        _redis.delete(key)
    except RedisError:
        pass


def allow(key: str, limit: int, window_seconds: int) -> bool:
    """Count one event; True while the count is within the limit."""
    return hit(key, window_seconds) <= limit