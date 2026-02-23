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
    Optimized to purge old client data to prevent memory leaks.
    """

    def __init__(self, app, calls: int = 60, period: int = 60):
        super().__init__(app)
        self.calls = calls
        self.period = period
        self.clients: dict[str, dict] = {}
        self.last_cleanup = time.time()

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request with rate limiting."""
        client_ip = request.client.host if request.client else "unknown"
        
        if request.url.path == "/health":
            return await call_next(request)
        
        now = time.time()
        
        # Periodic cleanup of stale clients (every 10 minutes)
        if now - self.last_cleanup > 600:
            stale_threshold = now - (self.period * 2)
            self.clients = {ip: data for ip, data in self.clients.items() if data["last_update"] > stale_threshold}
            self.last_cleanup = now
            
        if client_ip not in self.clients:
            self.clients[client_ip] = {"tokens": self.calls, "last_update": now}
            
        client_data = self.clients[client_ip]
        time_passed = now - client_data["last_update"]
        
        # Refill tokens
        client_data["tokens"] = min(
            self.calls,
            client_data["tokens"] + time_passed * (self.calls / self.period),
        )
        client_data["last_update"] = now
        
        if client_data["tokens"] >= 1:
            client_data["tokens"] -= 1
            response = await call_next(request)
            response.headers["X-RateLimit-Limit"] = str(self.calls)
            response.headers["X-RateLimit-Remaining"] = str(int(client_data["tokens"]))
            return response
        else:
            logger.warning("rate_limit_exceeded", client_ip=client_ip, path=request.url.path)
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": "Rate limit exceeded. Please try again later.",
                    "retry_after": int(self.period - time_passed),
                }
            )
