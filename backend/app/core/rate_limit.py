from collections import defaultdict, deque
import time
from typing import Deque, Dict
from fastapi import HTTPException, Request, status


class InMemoryRateLimiter:
    """Sliding-window rate limiter for sensitive endpoints."""

    def __init__(self, max_requests: int = 30, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.time()
        q = self._hits[key]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait before retrying.",
            )
        q.append(now)


auth_rate_limiter = InMemoryRateLimiter(max_requests=25, window_seconds=60)
sensitive_rate_limiter = InMemoryRateLimiter(max_requests=60, window_seconds=60)


def rate_limit_auth(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"auth:{client_ip}")


def rate_limit_sensitive(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    sensitive_rate_limiter.check(f"sensitive:{client_ip}")
