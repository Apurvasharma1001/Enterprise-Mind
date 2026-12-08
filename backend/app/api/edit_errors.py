from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.db.repositories.hierarchy_edits import EditConflict, EditNotAllowed, NotInScope

STATUS_OF_EDIT_ERROR = {
    NotInScope: status.HTTP_404_NOT_FOUND,
    EditNotAllowed: status.HTTP_403_FORBIDDEN,
    EditConflict: status.HTTP_409_CONFLICT,
}


async def reply_to_edit_error(request: Request, error: Exception) -> JSONResponse:
    # The same body shape as FastAPI's own error replies.
    return JSONResponse({"detail": str(error)}, status_code=STATUS_OF_EDIT_ERROR[type(error)])


def add_edit_error_replies(app: FastAPI) -> None:
    for error_type in STATUS_OF_EDIT_ERROR:
        app.add_exception_handler(error_type, reply_to_edit_error)
