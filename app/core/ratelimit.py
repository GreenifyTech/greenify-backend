import threading
import time
from collections import defaultdict, deque


from fastapi import HTTPException, Request

from app.config import settings


def client_ip(request: Request) -> str:
    """The caller's address.

    Behind a proxy (Vercel, a load balancer) every request arrives from the
    proxy, so the real address is the first hop in X-Forwarded-For. That header
    is client-controlled, so it is only trusted when TRUST_FORWARDED_FOR is on.
    """
    if settings.trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first
    return request.client.host if request.client else "unknown"


# Sign-in is the one route where a wrong answer must cost the caller something.
# Five attempts a minute for one address and one caller, and once that pair has
# failed five times in a row a minute of silence, so a list of passwords takes
# minutes rather than seconds. The refusal is a 429: the 401 body for a wrong
# password does not change, and it never says whether the address exists.
LOGIN_MAX_PER_MINUTE = 5
LOGIN_FAILURES_BEFORE_COOLOFF = 5
LOGIN_COOLOFF_SECONDS = 60
LOGIN_FAILURE_MEMORY_SECONDS = 900

_login_lock = threading.Lock()
_login_hits: dict[tuple[str, str], deque] = defaultdict(deque)
_login_failures: dict[tuple[str, str], list] = {}


def login_key(request: Request, email: str) -> tuple[str, str]:
    return (client_ip(request), (email or "").strip().lower())


def _last_seen(value) -> float:
    return value[-1] if isinstance(value, deque) else value[1]


def _prune_login_state(now: float) -> None:
    if len(_login_hits) <= 512 and len(_login_failures) <= 512:
        return
    for table in (_login_hits, _login_failures):
        for stale in [k for k, v in table.items() if not v or now - _last_seen(v) > LOGIN_FAILURE_MEMORY_SECONDS]:
            del table[stale]


def _too_many(seconds: int) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail="Too many sign-in attempts, try again in a minute",
        headers={"Retry-After": str(max(1, seconds))},
    )


def login_guard(request: Request, email: str) -> None:
    """Call before checking a password. Raises 429 when this pair has spent its
    attempts, and otherwise counts this one."""
    if not settings.rate_limit_enabled:
        return
    key = login_key(request, email)
    now = time.monotonic()
    with _login_lock:
        state = _login_failures.get(key)
        if state and state[2] > now:
            raise _too_many(int(state[2] - now) + 1)
        hits = _login_hits[key]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= LOGIN_MAX_PER_MINUTE:
            raise _too_many(60 - int(now - hits[0]))
        hits.append(now)
        _prune_login_state(now)


def login_failed(request: Request, email: str) -> None:
    """One wrong password. Five in a row start the cool-off."""
    if not settings.rate_limit_enabled:
        return
    key = login_key(request, email)
    now = time.monotonic()
    with _login_lock:
        state = _login_failures.get(key)
        if state is None or now - state[1] > LOGIN_FAILURE_MEMORY_SECONDS:
            state = [0, now, 0.0]
        state[0] += 1
        state[1] = now
        if state[0] >= LOGIN_FAILURES_BEFORE_COOLOFF:
            state[2] = now + LOGIN_COOLOFF_SECONDS
            state[0] = 0
        _login_failures[key] = state


def login_succeeded(request: Request, email: str) -> None:
    """A right password clears this pair's record."""
    key = login_key(request, email)
    with _login_lock:
        _login_failures.pop(key, None)
        _login_hits.pop(key, None)


def rate_limit(max_calls: int, per_seconds: int, scope: str = ""):
    """In-memory per-caller limiter (per process). Use Redis for multi-instance.

    scope separates independent limits (login vs signup vs AI calls) so one does
    not spend another's budget. This is per process: on serverless hosting each
    instance keeps its own counters, so the effective limit is max_calls times
    the number of warm instances. A shared store is the fix when that matters.
    """
    hits: dict[str, deque] = defaultdict(deque)

    def dep(request: Request):
        if not settings.rate_limit_enabled:
            return
        key = f"{scope}:{client_ip(request)}"
        now = time.monotonic()
        q = hits[key]
        while q and now - q[0] > per_seconds:
            q.popleft()
        if len(q) >= max_calls:
            raise HTTPException(status_code=429, detail="Too many requests, try again later")
        q.append(now)
        if len(hits) > 512:
            for stale in [k for k, dq in hits.items() if not dq or now - dq[-1] > per_seconds]:
                del hits[stale]

    return dep
