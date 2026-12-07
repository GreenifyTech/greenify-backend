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
