from rq import Worker

from procure_ai.services.jobs import recover_stuck_jobs
from procure_ai.task_queue import QUEUE_NAME, redis_conn

if __name__ == "__main__":
    fixed = recover_stuck_jobs()
    print(f"Worker starting. Recovered {fixed} stuck job(s).", flush=True)
    Worker([QUEUE_NAME], connection=redis_conn).work()