import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


def rate_limit(max_calls: int, per_seconds: int):
    """Simple per-IP in-memory limiter (per process). Use Redis for multi-instance."""
    hits: dict[str, deque] = defaultdict(deque)

    def dep(request: Request):
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        q = hits[ip]
        while q and now - q[0] > per_seconds:
            q.popleft()
        if len(q) >= max_calls:
            raise HTTPException(status_code=429, detail="Too many requests, try again later")
        q.append(now)

    return dep
