from collections import defaultdict, deque
import threading
import time

MAX_FAILURES = 8
WINDOW_SECONDS = 300

_failures: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def _recent(key: str) -> deque[float]:
    entries = _failures[key]
    while entries and entries[0] < time.monotonic() - WINDOW_SECONDS:
        entries.popleft()
    return entries


def is_blocked(key: str) -> bool:
    with _lock:
        blocked = len(_recent(key)) >= MAX_FAILURES
        if not _failures[key]:
            del _failures[key]
        return blocked


def record_failure(key: str) -> None:
    with _lock:
        _recent(key).append(time.monotonic())


def reset(key: str) -> None:
    with _lock:
        _failures.pop(key, None)
