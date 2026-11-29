"""
Phase 4 §5 — minimal in-memory rate limiting and login lockout.

No new network dependency: implemented directly as plain in-process state
so behavior is simple to reason about and test deterministically.

KNOWN LIMITATION (documented, not hidden): this state is per-process and
in-memory, so it does NOT coordinate across multiple backend processes or
instances. Fine for this prototype, which runs as a single process; a real
multi-instance deployment would need a shared store (e.g. Redis) instead.
"""
import time
from collections import defaultdict
from threading import Lock

_lock = Lock()
_hits = defaultdict(list)  # key -> list[timestamp]
_failed_logins = defaultdict(lambda: {"count": 0, "locked_until": 0.0})


def check_rate_limit(key: str, max_hits: int, window_seconds: float) -> bool:
    """Sliding-window rate limit. Returns True if this call is allowed (and
    records it), False if the caller is over the limit for this key."""
    now = time.time()
    with _lock:
        hits = [t for t in _hits[key] if now - t < window_seconds]
        if len(hits) >= max_hits:
            _hits[key] = hits
            return False
        hits.append(now)
        _hits[key] = hits
        return True


def record_failed_login(username: str, max_attempts: int, lockout_seconds: float):
    now = time.time()
    with _lock:
        entry = _failed_logins[username]
        entry["count"] += 1
        if entry["count"] >= max_attempts:
            entry["locked_until"] = now + lockout_seconds


def record_successful_login(username: str):
    with _lock:
        _failed_logins[username] = {"count": 0, "locked_until": 0.0}


def is_login_locked(username: str) -> float:
    """Returns the number of seconds still locked (0.0 if not locked)."""
    now = time.time()
    with _lock:
        entry = _failed_logins[username]
        return max(0.0, entry["locked_until"] - now)


def reset_all():
    """Test helper only — clears all in-memory rate-limit/lockout state."""
    with _lock:
        _hits.clear()
        _failed_logins.clear()
