"""JobQueue (ADR-0004): backend `thread` (dev/tests) y `rq` (Redis)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

from ..obs import logger
from ..runtime import Runtime


class JobQueue(Protocol):
    def enqueue(self, execution_id: str) -> str | None: ...
    def close(self) -> None: ...
    def ping(self) -> bool: ...


class ThreadJobQueue:
    def __init__(self, rt: Runtime) -> None:
        self._rt = rt
        self._pool = ThreadPoolExecutor(max_workers=rt.settings.thread_workers, thread_name_prefix="pf-job")

    def enqueue(self, execution_id: str) -> str | None:
        from .tasks import run_execution

        def _job() -> None:
            try:
                run_execution(execution_id, self._rt)
            except Exception:
                logger.error("job thread falló execution=%s", execution_id)

        self._pool.submit(_job)
        return f"thread:{execution_id[:8]}"

    def close(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)

    def ping(self) -> bool:
        return True


class RqJobQueue:
    TASK = "app.workers.tasks.run_execution_job"

    def __init__(self, rt: Runtime, connection=None) -> None:
        from redis import Redis
        from rq import Queue

        self._conn = connection or Redis.from_url(rt.settings.redis_url)
        self._queue = Queue(rt.settings.rq_queue_name, connection=self._conn,
                            default_timeout=rt.settings.job_timeout_s)
        self._timeout = rt.settings.job_timeout_s

    @property
    def queue(self):
        return self._queue

    def enqueue(self, execution_id: str) -> str | None:
        job = self._queue.enqueue(self.TASK, execution_id, job_timeout=self._timeout, retry=None,
                                  result_ttl=0, failure_ttl=3600)
        return job.id

    def close(self) -> None:
        pass

    def ping(self) -> bool:
        try:
            return bool(self._conn.ping())
        except Exception:
            return False


def make_queue(rt: Runtime) -> JobQueue:
    return RqJobQueue(rt) if rt.settings.job_backend == "rq" else ThreadJobQueue(rt)
