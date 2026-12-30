import logging
import threading
import time
from urllib.parse import quote

import httpx2
import pytest
import uvicorn
from api_helpers import upload
from fastapi.testclient import TestClient

from app.compare.models import Category
from app.main import create_app
from app.store import MemoryStore

KEY = {"left": "코드", "right": "코드", "kind": "code"}
PRICE = {"left": "단가", "right": "단가", "kind": "amount"}
SINGLE = {"type": "single", "column": "단가"}
DATE = {"left": "일자", "right": "일자"}
LEFT = "코드,일자,단가\nA,2026-01-05,100\nB,2026-01-06,200\nC,2026-01-07,300\nC,2026-01-07,300\n"
RIGHT = "코드,일자,단가\nA,2026-01-05,100\nB,2026-01-06,250\nD,2026-01-09,9\nC,2026-01-07,300\n"
MODES = {
    "changes": {"keys": [KEY], "values": [PRICE]},
    "roster": {"keys": [KEY]},
    "amounts": {"amount": {"left": SINGLE, "right": SINGLE}, "date": DATE},
    "sums": {"keys": [KEY], "amount": {"left": SINGLE, "right": SINGLE}},
}


def compare(client: TestClient, left: str, right: str, settings: dict) -> dict:
    refs = [
        {"source_id": upload(client, "a.csv", text.encode()).json()["id"]} for text in (left, right)
    ]
    body = {"left": refs[0], "right": refs[1], "settings": settings}
    response = client.post("/api/results", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def items(client: TestClient, result: dict, **body) -> dict:
    response = client.post("/api/results/items", json={"result_id": result["id"], **body})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("mode", MODES)
def test_카드의_건수와_분류로_거른_표의_건수가_같다(client: TestClient, mode: str) -> None:
    result = compare(client, LEFT, RIGHT, {"mode": mode, **MODES[mode]})
    summary = result["summary"]

    for category in Category:
        page = items(client, result, query={"categories": [category]})
        assert page["total"] == len(page["items"]) == summary["counts"][category]
        assert {item["category"] for item in page["items"]} <= {category}
    assert items(client, result)["total"] == summary["total"]
    issues = items(client, result, query={"issues": True})
    assert issues["total"] == summary["issues"]
    assert (
        sum(item["left_count"] + item["right_count"] for item in issues["items"])
        == summary["issue_rows"]
    )


def test_금액_열별_합계와_대표_열을_돌려준다(client: TestClient) -> None:
    columns = "코드,기본급,실지급액"
    pay = {"left": "기본급", "right": "기본급", "kind": "amount"}
    net = {"left": "실지급액", "right": "실지급액", "kind": "amount"}
    settings = {"mode": "changes", "keys": [KEY], "values": [pay, net]}

    result = compare(
        client, f"{columns}\nA,10,8\nB,10,8\nC,1,1\n", f"{columns}\nA,15,9.5\nB,7,8\n", settings
    )

    assert result["money"] == [
        {
            "column": {"left": "기본급", "right": "기본급"},
            "net": "2",
            "increase": "5",
            "decrease": "-3",
            "left_only": "1",
            "right_only": "0",
            "unknown": 0,
        },
        {
            "column": {"left": "실지급액", "right": "실지급액"},
            "net": "1.5",
            "increase": "1.5",
            "decrease": "0",
            "left_only": "1",
            "right_only": "0",
            "unknown": 0,
        },
    ]
    # 합계 성격의 열을 대표로 고름
    assert result["main_money"] == 1


def test_금액_열이_없는_비교는_금액_합계가_없다(client: TestClient) -> None:
    assert compare(client, LEFT, RIGHT, {"mode": "roster", "keys": [KEY]})["money"] == []


def test_인상률과_계산_불가_이유를_돌려준다(client: TestClient) -> None:
    settings = {"mode": "changes", "keys": [KEY], "values": [PRICE], "change_rate": True}
    result = compare(
        client, "코드,단가\nA,1000\nB,0\nC,\nD,5\n", "코드,단가\nA,1100\nB,5\nC,5\nD,\n", settings
    )

    page = items(client, result)
    assert [item["fields"][0]["rate"] for item in page["items"]] == [
        {"percent": "10.00", "problem": None},
        {"percent": None, "problem": "previous_zero"},
        {"percent": None, "problem": "previous_blank"},
        {"percent": None, "problem": "new_blank"},
    ]


def test_결과를_나눠_보내고_조건은_쪽을_넘겨도_유지된다(client: TestClient) -> None:
    left = "코드,단가\n" + "".join(f"K{i:04},{i}\n" for i in range(500))
    right = "코드,단가\n" + "".join(f"K{i:04},{i + i % 2}\n" for i in range(500))
    result = compare(client, left, right, {"mode": "changes", **MODES["changes"]})
    query = {"categories": ["changed"], "sort": "key", "descending": True}

    pages = [items(client, result, query=query, offset=n, limit=100) for n in (0, 100, 200)]

    assert [page["total"] for page in pages] == [250, 250, 250]
    found = [item["key"] for page in pages for item in page["items"]]
    assert found == [f"K{i:04}" for i in range(499, 0, -2)]
    too_many = {"result_id": result["id"], "limit": 201}
    assert client.post("/api/results/items", json=too_many).status_code == 422


def test_묶음을_펼치면_원본_행을_나눠_돌려준다(client: TestClient) -> None:
    left = "코드,단가\nA,250\n"
    right = "코드,단가\n" + "A,1\n" * 250
    result = compare(client, left, right, {"mode": "sums", **MODES["sums"]})
    (item,) = items(client, result)["items"]
    body = {"result_id": result["id"], "index": item["index"]}

    first = client.post("/api/results/detail", json=body).json()
    last = client.post("/api/results/detail", json={**body, "offset": 200}).json()

    assert (item["right_count"], item["right_numbers"]) == (250, [2, 3, 4])
    assert (first["right"]["total"], len(first["right"]["rows"])) == (250, 100)
    assert [row["number"] for row in last["right"]["rows"]] == list(range(202, 252))
    assert (first["left"]["rows"], last["left"]["rows"]) == (
        [{"number": 2, "values": ["A", "250"]}],
        [],
    )
    missing = client.post("/api/results/detail", json={**body, "index": 1})
    assert missing.status_code == 404


def test_접속_로그에_ID와_검색어와_파일_이름이_남지_않는다(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # 실제 접속 로그를 보려고 uvicorn을 띄움. log_config가 없으면 기록이 caplog로 전달됨
    server = uvicorn.Server(
        uvicorn.Config(create_app(MemoryStore(10**8)), port=0, log_config=None, log_level="debug")
    )
    thread = threading.Thread(target=server.run)
    with caplog.at_level(logging.DEBUG):
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                assert time.monotonic() < deadline
                time.sleep(0.02)
            port = server.servers[0].sockets[0].getsockname()[1]
            with httpx2.Client(base_url=f"http://127.0.0.1:{port}") as client:
                result = compare(client, LEFT, RIGHT, {"mode": "changes", **MODES["changes"]})
                source_id = upload(client, "비밀파일.csv", LEFT.encode()).json()["id"]
                items(client, result, query={"search": "비밀검색어"})
                ref = {"result_id": result["id"], "index": 0}
                for path in ("summary", "detail", "discard"):
                    client.post(f"/api/results/{path}", json=ref)
                for path in ("preview", "discard"):
                    client.post(f"/api/sources/{path}", json={"source_id": source_id})
        finally:
            server.should_exit = True
            thread.join(10)

    messages = "\n".join(
        record.getMessage() for record in caplog.records if record.name.startswith("uvicorn")
    )
    assert "POST /api/results/items" in messages
    assert "POST /api/sources/preview" in messages
    for secret in (result["id"], source_id, "비밀", quote("비밀")):
        assert secret not in messages
