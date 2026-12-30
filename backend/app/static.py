"""배포에서 프론트 빌드 결과를 API와 같은 서버로 제공."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope


class _Frontend(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        # assets의 파일 이름에는 내용의 해시가 있어 바뀌지 않음. 첫 화면은 배포마다 새로 확인
        fixed = path.replace("\\", "/").startswith("assets/") and response.status_code < 400
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if fixed else "no-cache"
        )
        return response


def install_frontend(app: FastAPI, directory: str | Path) -> None:
    """API 경로를 모두 등록한 뒤에 부름. 폴더가 없으면 시작할 때 오류가 남."""
    app.mount("/", _Frontend(directory=directory, html=True), name="frontend")
