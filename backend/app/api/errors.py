import logging
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import UserError
from app.readers import ReadErrorCode

logger = logging.getLogger("tallydesk")

# 나머지 사용자 오류는 422
_STATUS_CODES = {
    ReadErrorCode.FILE_TOO_LARGE: 413,
    "export_too_large": 413,
    "not_found": 404,
    "expired": 410,
    "store_full": 503,
    "server_busy": 503,
    "upload_timeout": 408,
    "google_unavailable": 502,
    "redirect_blocked": 502,
}


def error_response(status: int, code: str, message: str, solution: str) -> JSONResponse:
    body = {"code": code, "message": message, "solution": solution}
    return JSONResponse({"error": body}, status_code=status)


class SafeErrorMiddleware:
    """예상 못 한 오류를 종류와 코드 위치만 기록. 예외 메시지에는 셀 값이 섞일 수 있음."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = False

        async def track_start(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self._app(scope, receive, track_start)
        except Exception as error:
            frames = traceback.extract_tb(error.__traceback__)[-5:]
            places = " > ".join(f"{frame.filename}:{frame.lineno}" for frame in frames)
            logger.error("처리하지 못한 오류 %s (%s)", type(error).__name__, places)
            if started:
                raise RuntimeError("응답을 보내는 중 오류가 발생함") from None
            response = error_response(
                500,
                "internal_error",
                "서버에서 처리하지 못한 오류가 발생했습니다.",
                "다시 시도해 주세요. 계속되면 파일을 엑셀에서 새로 저장해 올려 주세요.",
            )
            await response(scope, receive, send)


def install_error_handlers(app: FastAPI) -> None:
    app.add_middleware(SafeErrorMiddleware)

    @app.exception_handler(UserError)
    async def handle_user_error(_: Request, error: UserError) -> JSONResponse:
        status = _STATUS_CODES.get(error.code, 422)
        return error_response(status, error.code, error.message, error.solution)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
        # 기본 응답은 입력값을 되돌려주므로 쓰지 않음
        return error_response(
            422,
            "invalid_request",
            "요청 내용이 올바르지 않습니다.",
            "입력한 값을 확인하고 다시 시도해 주세요.",
        )
