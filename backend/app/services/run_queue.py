from contextlib import contextmanager
import threading

from app.config import settings

_slots = threading.BoundedSemaphore(settings.max_concurrent_runs)
_lock = threading.Lock()
_active_users: set[int] = set()
_waiting = 0


class GraderBusyError(Exception):
    pass


@contextmanager
def run_slot(reject_when_full: bool = True):
    global _waiting
    with _lock:
        if reject_when_full and _waiting >= settings.max_queued_runs:
            raise GraderBusyError("The grader is busy right now, try again in a minute")
        _waiting += 1
    try:
        _slots.acquire()
    finally:
        with _lock:
            _waiting -= 1
    try:
        yield
    finally:
        _slots.release()


@contextmanager
def one_run_per_user(user_id: int):
    with _lock:
        if user_id in _active_users:
            raise GraderBusyError("Your previous run is still going, wait for it to finish")
        _active_users.add(user_id)
    try:
        yield
    finally:
        with _lock:
            _active_users.discard(user_id)
