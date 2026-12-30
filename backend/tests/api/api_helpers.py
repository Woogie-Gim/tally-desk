import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import quote

import httpx2
import uvicorn
from httpx2 import Response

from app.main import create_app
from app.store import MemoryStore


def upload(client, filename: str, data) -> Response:
    return client.post("/api/sources/file", content=data, headers={"X-Filename": quote(filename)})


@contextmanager
def live_server(store: MemoryStore) -> Iterator[httpx2.Client]:
    """실제 접속 로그와 동시 요청을 보려고 uvicorn을 띄움."""
    # log_config가 없으면 기록이 caplog로 전달됨
    config = uvicorn.Config(create_app(store), port=0, log_config=None, log_level=logging.DEBUG)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            assert time.monotonic() < deadline
            time.sleep(0.02)
        port = server.servers[0].sockets[0].getsockname()[1]
        with httpx2.Client(base_url=f"http://127.0.0.1:{port}", timeout=60) as client:
            yield client
    finally:
        server.should_exit = True
        thread.join(10)
