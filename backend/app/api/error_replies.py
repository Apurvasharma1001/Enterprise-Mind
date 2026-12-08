"""Turn the exceptions that routes let through into JSON error replies."""

import logging
import math
from datetime import UTC, datetime

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.db.repositories.hierarchy_edits import EditConflict, EditNotAllowed, NotInScope
from app.db.repositories.repository_links import RepositoryNotLinkable
from app.github.client import GitHubRequestFailed, GitHubTokenMissing
from app.github.rate_limit import RateLimitExhausted

logger = logging.getLogger(__name__)

STATUS_OF_ERROR: dict[type[Exception], int] = {
    NotInScope: status.HTTP_404_NOT_FOUND,
    EditNotAllowed: status.HTTP_403_FORBIDDEN,
    EditConflict: status.HTTP_409_CONFLICT,
    RepositoryNotLinkable: status.HTTP_422_UNPROCESSABLE_CONTENT,
    GitHubRequestFailed: status.HTTP_502_BAD_GATEWAY,
    GitHubTokenMissing: status.HTTP_503_SERVICE_UNAVAILABLE,
    RateLimitExhausted: status.HTTP_503_SERVICE_UNAVAILABLE,
}


async def reply_to_error(request: Request, error: Exception) -> JSONResponse:
    status_code = STATUS_OF_ERROR[type(error)]
    headers: dict[str, str] = {}
    if isinstance(error, RateLimitExhausted):
        headers["Retry-After"] = str(seconds_until(error.retry_at))
    # A 5xx reply means the server or GitHub needs attention, so it is logged for whoever runs it.
    if status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        logger.warning("answered %s to %s: %s", status_code, request.url.path, error)
    # The same body shape as FastAPI's own error replies.
    return JSONResponse({"detail": str(error)}, status_code=status_code, headers=headers)


def seconds_until(moment: datetime) -> int:
    # Retry-After counts whole seconds; at least one, so a client does not retry at once.
    return max(1, math.ceil((moment - datetime.now(UTC)).total_seconds()))


def add_error_replies(app: FastAPI) -> None:
    for error_type in STATUS_OF_ERROR:
        app.add_exception_handler(error_type, reply_to_error)
