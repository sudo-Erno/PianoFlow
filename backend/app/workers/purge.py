"""Retención idempotente: `python -m app.workers.purge` (una pasada) o `--every SEGUNDOS` (bucle, SIGTERM limpio)."""

from __future__ import annotations

import argparse
import signal
import threading

from ..obs import logger
from ..runtime import get_default_runtime
from ..services.retention import purge_expired


def run_loop(rt, every: int, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            purge_expired(rt)
        except Exception as e:
            logger.error("purge falló tipo=%s", type(e).__name__)
        stop.wait(every)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=0, help="segundos entre pasadas; 0 = una sola pasada")
    args = ap.parse_args(argv)
    rt = get_default_runtime()
    if args.every <= 0:
        print(purge_expired(rt))
        return
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    run_loop(rt, args.every, stop)
    rt.dispose()


if __name__ == "__main__":
    main()
