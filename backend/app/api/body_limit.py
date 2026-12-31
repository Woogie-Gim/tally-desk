"""업로드를 제외한 요청 본문의 크기 제한. JSON으로 해석하기 전에 막음."""

import asyncio

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.errors import error_response
from app.body import declares_more_than
from app.readers.limits import MB

# 열 200개의 이름이 모두 한글 255자여도 설정 요청이 들어가는 크기
MAX_JSON_BYTES = MB
# 알린 크기만큼 보내지 않고 멈춘 연결을 끊음
RECEIVE_TIMEOUT = 60
# 파일 크기 제한을 따로 적용하는 경로
_UPLOAD = ("POST", "/api/sources/file")


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or (scope["method"], scope["path"]) == _UPLOAD:
            await self._app(scope, receive, send)
            return
        response = None
        body = bytearray()
        too_large = declares_more_than(Headers(scope=scope).get("content-length"), MAX_JSON_BYTES)
        try:
            # 알려온 크기와 관계없이 실제로 받은 양을 셈
            async with asyncio.timeout(RECEIVE_TIMEOUT):
                more = not too_large
                while more:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > MAX_JSON_BYTES:
                        too_large = True
                        break
                    body += chunk
                    more = message.get("more_body", False)
        except TimeoutError:
            response = error_response(
                408,
                "request_timeout",
                "요청을 받는 데 너무 오래 걸려 중단했습니다.",
                "인터넷 연결을 확인하고 다시 시도해 주세요.",
            )
        if too_large:
            response = error_response(
                413,
                "request_too_large",
                f"요청 내용이 {MAX_JSON_BYTES // MB}MB를 넘습니다.",
                "열 이름이 아주 길면 파일에서 줄이거나 필요한 열만 남겨 다시 올려 주세요.",
            )
        if response:
            await response(scope, receive, send)
            return

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                # 그 뒤의 연결 끊김은 원래대로 전달
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self._app(scope, replay, send)
