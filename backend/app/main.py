from fastapi import FastAPI

from app.api import health
from app.version import APP_VERSION


def create_app() -> FastAPI:
    # 정적 파일 경로와 겹치지 않도록 API는 모두 /api 아래에 둠
    app = FastAPI(
        title="TallyDesk API",
        version=APP_VERSION,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.include_router(health.router, prefix="/api")
    return app


app = create_app()
