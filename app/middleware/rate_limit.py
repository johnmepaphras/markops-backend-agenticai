"""Production-ready rate limiting middleware."""

import time
from collections import defaultdict
from typing import Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
from app.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware using token bucket algorithm.
    
    Limits requests per IP address.
    """

    def __init__(self, app, calls: int = 60, period: int = 60):
        """
        Initialize rate limiter.
        
        Args:
            app: FastAPI application
            calls: Number of calls allowed per period
            period: Time period in seconds
        """
        super().__init__(app)
        self.calls = calls
        self.period = period
        self.clients: dict[str, dict] = defaultdict(
            lambda: {"tokens": calls, "last_update": time.time()}
        )

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request with rate limiting."""
        # Get client IP
        client_ip = request.client.host if request.client else "unknown"
        
        # Skip rate limiting for health check
        if request.url.path == "/health":
            return await call_next(request)
        
        # Update tokens
        now = time.time()
        client_data = self.clients[client_ip]
        time_passed = now - client_data["last_update"]
        
        # Refill tokens based on time passed
        client_data["tokens"] = min(
            self.calls,
            client_data["tokens"] + time_passed * (self.calls / self.period),
        )
        client_data["last_update"] = now
        
        # Check if request is allowed
        if client_data["tokens"] >= 1:
            client_data["tokens"] -= 1
            response = await call_next(request)
            
            # Add rate limit headers
            response.headers["X-RateLimit-Limit"] = str(self.calls)
            response.headers["X-RateLimit-Remaining"] = str(int(client_data["tokens"]))
            response.headers["X-RateLimit-Reset"] = str(
                int(now + (self.period - time_passed))
            )
            
            return response
        else:
            # Rate limit exceeded
            logger.warning("rate_limit_exceeded", client_ip=client_ip, path=request.url.path)
            
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": "Rate limit exceeded. Please try again later.",
                    "retry_after": int(self.period - time_passed),
                },
                headers={
                    "Retry-After": str(int(self.period - time_passed)),
                    "X-RateLimit-Limit": str(self.calls),
                    "X-RateLimit-Remaining": "0",
                },
            )
