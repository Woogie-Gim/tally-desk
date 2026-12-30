import asyncio
import io
import logging
import threading

import httpx2
import pytest
from api_helpers import upload
from conftest import FakeClock
from fastapi.testclient import TestClient
from openpyxl import Workbook
from xlsx_helpers import make_xlsx

from app import sources
from app.main import create_app
from app.store import MemoryStore

MB = 1024 * 1024


def preview_of(client: TestClient, source: dict, **change: object) -> dict:
    body = {"source_id": source["id"], **change}
    return client.post("/api/sources/preview", json=body).json()


def test_올린_파일의_시트와_미리보기를_돌려준다(client: TestClient) -> None:
    data = make_xlsx(["1월 명단"], [], ["사번", "이름"], *[[f"{i:05}", "가"] for i in range(30)])

    response = upload(client, "1월 명단.xlsx", data)

    assert response.status_code == 200
    body = response.json()
    assert body["origin"] == "file"
    assert (body["label"], body["format"], body["sheets"]) == ("1월 명단.xlsx", "xlsx", ["Sheet"])
    assert body["expires_in"] == 30 * 60
    preview = body["preview"]
    assert (preview["header_row"], preview["guessed_header_row"], preview["data_rows"]) == (
        3,
        3,
        30,
    )
    assert [column["name"] for column in preview["columns"]] == ["사번", "이름"]
    assert len(preview["rows"]) == 20
    assert preview["rows"][0] == {"number": 1, "values": ["1월 명단"]}
    assert preview["rows"][2] == {"number": 4, "values": ["00000", "가"]}
    assert preview["problem"] is None


def test_헤더_행을_바꿔도_파일을_다시_읽지_않는다(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = upload(client, "a.xlsx", make_xlsx(["가", "나"], ["다", "라"], ["마", "바"])).json()

    def fail(*_: object) -> None:
        raise AssertionError("파일을 다시 읽음")

    monkeypatch.setattr(sources, "read_sheet", fail)
    preview = client.post(
        "/api/sources/preview", json={"source_id": source["id"], "header_row": 2}
    ).json()

    assert [column["name"] for column in preview["columns"]] == ["다", "라"]
    assert (preview["guessed_header_row"], preview["data_rows"]) == (1, 1)


def test_첫_시트가_비어도_다른_시트를_고를_수_있다(client: TestClient) -> None:
    workbook = Workbook()
    workbook.active.title = "표지"
    workbook.create_sheet("자료").append(["사번"])
    workbook["자료"].append(["00123"])
    buffer = io.BytesIO()
    workbook.save(buffer)

    source = upload(client, "a.xlsx", buffer.getvalue()).json()
    assert source["preview"]["problem"]["code"] == "empty_sheet"
    preview = client.post(
        "/api/sources/preview", json={"source_id": source["id"], "sheet": "자료"}
    ).json()

    assert (preview["problem"], preview["data_rows"]) == (None, 1)


def test_데이터가_없는_헤더_행을_고르면_이유와_미리보기를_함께_준다(client: TestClient) -> None:
    source = upload(client, "a.csv", b"a,b\n1,2\n").json()

    preview = client.post(
        "/api/sources/preview", json={"source_id": source["id"], "header_row": 3}
    ).json()

    assert preview["problem"]["code"] == "header_not_found"
    assert len(preview["rows"]) == 2


def test_계산값_없는_수식은_경고로_알린다(client: TestClient) -> None:
    preview = upload(client, "a.xlsx", make_xlsx(["코드", "합계"], ["1", "=1+1"])).json()["preview"]

    assert "1개 있습니다(합계 열)" in preview["warnings"][0]
    assert preview["columns"] == [
        {"name": "코드", "uncalculated_rows": 0},
        {"name": "합계", "uncalculated_rows": 1},
    ]


def test_읽을_수_없는_파일은_원인과_해결_방법을_알린다(client: TestClient) -> None:
    response = upload(client, "a.xlsx", b"broken")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "corrupt_file"
    assert error["message"] and error["solution"]


def test_알려온_크기가_10MB를_넘으면_본문을_받지_않는다(client: TestClient) -> None:
    response = client.post(
        "/api/sources/file",
        content=b"",
        headers={"X-Filename": "a.csv", "Content-Length": str(10 * MB + 1)},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"


def test_크기를_알리지_않아도_10MB를_넘는_순간_받기를_멈춘다(store: MemoryStore) -> None:
    # TestClient는 본문을 끝까지 읽어버려 서버가 받아간 양을 직접 셈
    received = 0
    statuses = []

    async def receive() -> dict:
        nonlocal received
        received += 1
        return {"type": "http.request", "body": b"a" * MB, "more_body": received < 100}

    async def send(message: dict) -> None:
        if message["type"] == "http.response.start":
            statuses.append(message["status"])

    async def scenario() -> None:
        app = create_app(store)
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/sources/file",
            "headers": [(b"x-filename", b"a.csv")],
            "query_string": b"",
        }
        async with app.router.lifespan_context(app):
            await app(scope, receive, send)

    asyncio.run(scenario())

    assert statuses == [413]
    # 11번째 조각에서 제한을 넘음
    assert received == 11


def test_만료된_ID와_없는_ID를_구분해_알린다(client: TestClient, clock: FakeClock) -> None:
    source = upload(client, "a.csv", b"a\n1\n").json()

    missing = client.post("/api/sources/preview", json={"source_id": "unknown"})
    clock.now = 30 * 60
    expired = client.post("/api/sources/preview", json={"source_id": source["id"]})

    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "not_found")
    assert (expired.status_code, expired.json()["error"]["code"]) == (410, "expired")


def test_지운_파일은_더_쓸_수_없다(client: TestClient, store: MemoryStore) -> None:
    source = upload(client, "a.csv", b"a\n1\n").json()

    assert client.post("/api/sources/discard", json={"source_id": source["id"]}).status_code == 204
    assert client.post("/api/sources/preview", json={"source_id": source["id"]}).status_code == 404
    assert store.used_bytes() == 0


def test_보관량이_가득_차면_거절한다() -> None:
    with TestClient(create_app(MemoryStore(1000))) as client:
        response = upload(client, "a.csv", b"a\n" + b"value\n" * 100)

    assert (response.status_code, response.json()["error"]["code"]) == (503, "store_full")


def test_파일을_읽는_동안에도_상태_확인에_응답한다(
    store: MemoryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release = threading.Event(), threading.Event()
    original = sources.read_sheet

    def slow_read(*args: object) -> object:
        started.set()
        assert release.wait(10)
        return original(*args)

    monkeypatch.setattr(sources, "read_sheet", slow_read)

    async def scenario() -> tuple[int, bool, int]:
        app = create_app(store)
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app), base_url="http://test"
            ) as client,
        ):
            uploading = asyncio.create_task(
                client.post("/api/sources/file", content=b"a\n1\n", headers={"X-Filename": "a.csv"})
            )
            await asyncio.to_thread(started.wait, 10)
            health = await client.get("/api/health")
            still_reading = not uploading.done()
            release.set()
            return health.status_code, still_reading, (await uploading).status_code

    assert asyncio.run(scenario()) == (200, True, 200)


def test_오류가_나도_로그에_셀_값을_남기지_않는다(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(*_: object) -> None:
        raise ValueError("비밀-셀-값")

    monkeypatch.setattr(sources, "read_sheet", explode)
    with caplog.at_level(logging.DEBUG):
        response = upload(client, "비밀-파일.csv", "비밀-셀-값\n1\n".encode())

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "ValueError" in caplog.text
    assert "비밀" not in caplog.text + response.text
