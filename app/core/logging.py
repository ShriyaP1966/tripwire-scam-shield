"""Request logging: request id, method, path, status, duration and verdict band. Never message text."""

from __future__ import annotations

import logging
import sys
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

log = logging.getLogger("tripwire")


def configure(level: str) -> None:
    """Send the ``tripwire`` logger to stdout at the given level."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.handlers[:] = [handler]
    log.setLevel(level)
    log.propagate = False


class RequestLogMiddleware(BaseHTTPMiddleware):
    """Logs one line per API request: id, method, path, status, time and band. Never the message."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Time the request and log its metadata."""
        rid = uuid.uuid4().hex[:12]
        request.state.rid = rid
        start = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-Id"] = rid
        if request.url.path.startswith("/api/"):
            band = getattr(request.state, "band", "-")
            log.info(
                "rid=%s %s %s %s %.1fms band=%s",
                rid,
                request.method,
                request.url.path,
                response.status_code,
                ms,
                band,
            )
        return response
