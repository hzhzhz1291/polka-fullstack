import os
import signal
import subprocess
from collections.abc import Callable
from threading import Event
from time import monotonic
from urllib.request import urlopen

from redis import Redis
from redis.exceptions import RedisError


def wait_ready(check: Callable[[], object], processes, stop: Event, label: str):
    deadline = monotonic() + 50
    while not stop.is_set() and monotonic() < deadline:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError(f"Дочерний процесс остановился при запуске {label}")
        try:
            if check():
                return
        except (OSError, RedisError):
            pass
        stop.wait(0.5)
    if not stop.is_set():
        raise RuntimeError(f"{label} не вышел в рабочее состояние")


def health(port):
    with urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
        return response.status == 200


def main():
    stop = Event()
    for stop_signal in (signal.SIGTERM, signal.SIGINT):
        signal.signal(stop_signal, lambda *_: stop.set())

    url = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
    os.environ["REDIS_URL"] = url
    port = int(os.environ.get("PORT", "8000"))
    processes = []

    def start(command):
        processes.append(subprocess.Popen(command, start_new_session=True))

    try:
        start(["redis-server", "--bind", "127.0.0.1", "--port", "6379",
               "--protected-mode", "yes", "--save", "", "--appendonly", "no",
               "--maxmemory", "64mb", "--maxmemory-policy", "noeviction"])
        with Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1) as redis:
            wait_ready(redis.ping, processes, stop, "Redis")
        if stop.is_set():
            return 0
        start(["sh", "./start-web.sh"])
        wait_ready(lambda: health(port), processes, stop, "FastAPI")
        if stop.is_set():
            return 0
        start(["celery", "-A", "app.worker:celery", "worker", "--beat",
               "--schedule=/tmp/polka-celerybeat", "--concurrency=1", "--loglevel=INFO"])
        while not stop.wait(0.5):
            if any(process.poll() is not None for process in processes):
                return 1
        return 0
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for process in reversed(processes):
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
