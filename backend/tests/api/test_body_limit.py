import asyncio
import json
import socket

import pytest
from api_helpers import live_server, upload
from fastapi.testclient import TestClient
from httpx2 import Response

from app.api import body_limit
from app.api.body_limit import MAX_JSON_BYTES
from app.main import create_app
from app.store import MemoryStore

PATH = "/api/settings/suggest"
JSON = {"Content-Type": "application/json"}


def padded(size: int) -> bytes:
    """서버가 해석할 수 있는 정확히 size바이트짜리 요청."""
    body = json.dumps({"result_id": "없음"}).encode()
    return body + b" " * (size - len(body))


def test_상한까지는_받고_1바이트라도_넘으면_거절한다(client: TestClient) -> None:
    # 없는 결과라는 답은 본문이 처리됐다는 뜻
    path = "/api/results/summary"
    assert client.post(path, content=padded(MAX_JSON_BYTES), headers=JSON).status_code == 404

    response = client.post(path, content=padded(MAX_JSON_BYTES + 1), headers=JSON)
    assert response.status_code == 413
    error = response.json()["error"]
    assert error["code"] == "request_too_large"
    assert "1MB" in error["message"] and error["solution"]


def test_업로드는_파일_크기_제한만_적용한다(client: TestClient) -> None:
    data = b"a\n1\n" + b"\n" * (2 * MAX_JSON_BYTES)

    assert upload(client, "a.csv", data).status_code == 200


def call(headers: list, chunk: bytes, count: int, path: str = PATH) -> tuple[list[int], int]:
    """서버가 실제로 받아간 조각 수를 세려고 앱을 직접 부름."""
    received, statuses = 0, []

    async def receive() -> dict:
        nonlocal received
        received += 1
        if received > count:
            await asyncio.Event().wait()
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def send(message: dict) -> None:
        if message["type"] == "http.response.start":
            statuses.append(message["status"])

    scope = {
        "type": "http",
        "method": "POST",
        "path": path,
        "headers": headers,
        "query_string": b"",
    }
    asyncio.run(create_app(MemoryStore(1))(scope, receive, send))
    return statuses, received


def test_알려온_크기가_상한을_넘으면_본문을_받지_않는다() -> None:
    for size in (str(MAX_JSON_BYTES + 1), "9" * 5000):
        assert call([(b"content-length", size.encode())], b"a", 5) == ([413], 0)


@pytest.mark.parametrize("path", [PATH, "/api/unknown", "/api/sources/file/"])
@pytest.mark.parametrize("headers", [[], [(b"content-length", b"10")]])
def test_크기를_알리지_않거나_작게_알려도_상한에서_받기를_멈춘다(headers: list, path: str) -> None:
    quarter = b"a" * (MAX_JSON_BYTES // 4)

    # 네 조각이 상한이고 다섯째에서 멈춤
    assert call(headers, quarter, 100, path) == ([413], 5)


def test_알린_크기만큼_보내지_않고_멈추면_끊는다(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(body_limit, "RECEIVE_TIMEOUT", 0.05)

    assert call([(b"content-length", b"1000")], b"a", 1) == ([408], 2)


def test_실제_서버에서도_크기가_없거나_다른_요청을_막는다(store: MemoryStore) -> None:
    head = b"POST /api/results/summary HTTP/1.1\r\nHost: a\r\nContent-Type: application/json\r\n"
    chunk = b"40000\r\n" + b" " * 0x40000 + b"\r\n"
    with live_server(store) as client:

        def raw(data: bytes) -> bytes:
            address = (client.base_url.host, client.base_url.port)
            with socket.create_connection(address, timeout=10) as connection:
                connection.sendall(data)
                return connection.recv(65536)

        # 크기 없이 나눠 보내 상한을 넘김
        assert b" 413 " in raw(head + b"Transfer-Encoding: chunked\r\n\r\n" + chunk * 4 + b"1\r\n ")
        # 실제보다 작게 알리면 알린 만큼만 읽혀 잘린 JSON이 됨
        assert b" 422 " in raw(head + b"Content-Length: 5\r\n\r\n" + padded(1000))
        # 숫자가 아닌 크기는 서버가 거절
        assert b" 400 " in raw(head + b"Content-Length: abc\r\n\r\n{}")
        assert client.get("/api/health").status_code == 200


def test_열_200개의_긴_이름을_모두_쓴_설정도_통과한다(client: TestClient) -> None:
    names = [f"{i:03}" + "가" * 252 for i in range(200)]
    pairs = [{"left": name, "right": name, "kind": "amount"} for name in names]
    # 양쪽 열을 기준 열과 비교 열에 모두 넣은 가장 큰 설정
    settings = {"mode": "changes", "keys": pairs, "values": pairs}

    def refs(columns: list[str]) -> dict:
        data = (",".join(columns) + "\n" + ",".join(["1"] * 200) + "\n").encode()
        ids = [upload(client, "a.csv", data).json()["id"] for _ in range(2)]
        return {"left": {"source_id": ids[0]}, "right": {"source_id": ids[1]}}

    def post(path: str, body: dict) -> tuple[int, Response]:
        content = json.dumps(body, ensure_ascii=False).encode()
        return len(content), client.post(path, content=content, headers=JSON)

    _, compared = post("/api/results", {**refs(names), "settings": settings})
    assert compared.status_code == 200
    assert compared.json()["summary"]["counts"]["match"] == 1

    # 이전 열 목록까지 보내는 가장 큰 요청. 긴 이름끼리의 추천은 느려 지금 파일의 이름은 짧게 둠
    previous = {"settings": settings, "left_columns": names, "right_columns": names}
    body = {**refs([f"열{i}" for i in range(200)]), "mode": "changes", "previous": previous}
    size, suggested = post(PATH, body)
    assert MAX_JSON_BYTES * 0.8 < size <= MAX_JSON_BYTES
    assert suggested.status_code == 200
