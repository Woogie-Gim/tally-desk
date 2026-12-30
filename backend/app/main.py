import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI

from app.api import compare, health, limits, results, samples, sources
from app.api.errors import install_error_handlers
from app.api.state import AppState
from app.config import ServerLimits, load_limits
from app.readers.limits import MB
from app.store import MemoryStore
from app.version import APP_VERSION
from app.worker import HeavyWorker

PURGE_INTERVAL_SECONDS = 60


async def _purge_forever(store: MemoryStore) -> None:
    # 요청이 없어도 만료된 자료를 지움
    while True:
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)
        store.purge()


def create_app(
    store: MemoryStore | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
    server_limits: ServerLimits | None = None,
) -> FastAPI:
    """인자는 테스트에서 시계, 용량, 외부 응답을 바꿀 때 씀. 평소에는 환경변수를 따름."""
    server_limits = server_limits or load_limits()
    if store is None:
        store = MemoryStore(server_limits.store_mb * MB)
    # 요청 주소에 구글 문서 ID가 들어가므로 접속 기록을 남기지 않음
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx2.AsyncClient(transport=transport, timeout=15) as http:
            worker = HeavyWorker(
                server_limits.heavy_jobs, server_limits.waiting_jobs, server_limits.wait_seconds
            )
            app.state.tallydesk = AppState(store, worker, http, server_limits)
            purge_task = asyncio.create_task(_purge_forever(store))
            try:
                yield
            finally:
                purge_task.cancel()

    # 정적 파일 경로와 겹치지 않도록 API는 모두 /api 아래에 둠
    app = FastAPI(
        title="TallyDesk API",
        version=APP_VERSION,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    for module in (health, limits, sources, samples, compare, results):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
