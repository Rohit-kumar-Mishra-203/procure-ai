from redis import Redis
from rq import Queue

from procure_ai.config import settings

QUEUE_NAME = "research"

redis_conn = Redis.from_url(settings.redis_url)
queue = Queue(QUEUE_NAME, connection=redis_conn)


def enqueue_job(job_id: str) -> None:
    """Put a research job on the queue. Raises if Redis is unreachable."""
    queue.enqueue(
        "procure_ai.services.jobs.run_job",  # string path: the API never imports the heavy code
        job_id,
        job_timeout=settings.job_timeout_seconds,
        result_ttl=0,  # results live in Postgres, not Redis
        failure_ttl=86400,
    )