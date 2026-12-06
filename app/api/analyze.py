"""POST /api/analyze."""

from __future__ import annotations

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.ratelimit import TokenBucket, retry_after_header
from app.engine.analyzer import ContextError, analyse
from app.schemas import AnalyzeRequest, AnalyzeResponse

router = APIRouter()
_bucket = TokenBucket(get_settings().rate_limit_per_min)


def client_key(request: Request) -> str:
    """Rate-limit key for a request: the client IP as seen through the proxy."""
    return request.client.host if request.client else "unknown"


@router.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze(body: AnalyzeRequest, request: Request) -> AnalyzeResponse:
    """Analyse one message and return the full explained verdict."""
    wait = _bucket.take(client_key(request))
    if wait:
        raise ApiError(
            429,
            "rate_limited",
            "Too many checks. Please wait a moment.",
            {"Retry-After": retry_after_header(wait)},
        )
    limit = get_settings().max_input_chars
    if len(body.text) > limit:
        raise ApiError(413, "too_large", f"Please paste at most {limit} characters.")
    try:
        result = await run_in_threadpool(analyse, body)
    except ContextError as exc:
        raise ApiError(422, "invalid_context", str(exc)) from exc
    request.state.band = result.verdict.band
    return result
