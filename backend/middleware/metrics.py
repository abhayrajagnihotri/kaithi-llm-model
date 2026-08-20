"""Prometheus metrics for API and AI monitoring."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

REQUEST_COUNT = Counter(
    "kaithi_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "kaithi_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path"],
)
TRANSLATION_COUNT = Counter(
    "kaithi_translations_total",
    "Translation requests",
    ["kind", "status"],
)
TRANSLATION_FAILURES = Counter(
    "kaithi_translation_failures_total",
    "Failed translation requests",
    ["kind"],
)
MODEL_LOADED = Gauge(
    "kaithi_model_loaded",
    "Whether production model is loaded (1=yes)",
)


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path == "/metrics":
            return await call_next(request)

        start = __import__("time").perf_counter()
        response = await call_next(request)
        elapsed = __import__("time").perf_counter() - start
        path = request.url.path
        REQUEST_COUNT.labels(request.method, path, str(response.status_code)).inc()
        REQUEST_LATENCY.labels(request.method, path).observe(elapsed)
        return response


def metrics_endpoint() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def record_translation(kind: str, success: bool) -> None:
    status = "success" if success else "failure"
    TRANSLATION_COUNT.labels(kind, status).inc()
    if not success:
        TRANSLATION_FAILURES.labels(kind).inc()


def set_model_loaded(loaded: bool) -> None:
    MODEL_LOADED.set(1 if loaded else 0)
