"""Structured request logging middleware."""

from __future__ import annotations

import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("kaithi.access")


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        start = time.perf_counter()
        response: Response | None = None
        error: str | None = None

        try:
            response = await call_next(request)
            return response
        except Exception as exc:
            error = str(exc)
            raise
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            status_code = response.status_code if response else 500
            origin = request.headers.get("origin")
            has_session_cookie = "kaithi_session=" in (request.headers.get("cookie") or "")
            logger.info(
                "request method=%s path=%s status=%s duration_ms=%.2f request_id=%s "
                "origin=%s session_cookie=%s error=%s",
                request.method,
                request.url.path,
                status_code,
                duration_ms,
                request_id,
                origin or "-",
                has_session_cookie,
                error,
            )
            if response is not None:
                response.headers["X-Request-ID"] = request_id
