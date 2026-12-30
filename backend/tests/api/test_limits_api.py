from collections.abc import Iterator

import pytest
from api_helpers import upload
from fastapi.testclient import TestClient

from app.config import ServerLimits
from app.main import create_app

KEY = {"left": "코드", "right": "코드", "kind": "code"}


@pytest.fixture
def small() -> Iterator[TestClient]:
    limits = ServerLimits(file_mb=1, uncompressed_mb=1, rows=30, export_cells=5, waiting_jobs=1)
    with TestClient(create_app(server_limits=limits)) as client:
        yield client


def test_설정한_제한을_화면에_알린다(small: TestClient, client: TestClient) -> None:
    assert small.get("/api/limits").json() == {
        "max_file_mb": 1,
        "max_rows": 30,
        "max_export_cells": 5,
    }
    assert client.get("/api/limits").json() == {
        "max_file_mb": 10,
        "max_rows": 50_000,
        "max_export_cells": 1_500_000,
    }


def test_넘은_제한의_실제_값과_해결_방법을_알린다(small: TestClient) -> None:
    big = upload(small, "a.csv", b"a\n" * 600_000)
    assert big.status_code == 413
    assert big.json()["error"]["message"] == "파일이 1MB를 넘습니다."

    long = upload(small, "a.csv", "코드\n".encode() + b"1\n" * 60)
    assert long.json()["error"]["message"] == "데이터가 30행을 넘습니다."
    # 헤더를 바꿔 셀 때도 같은 제한을 씀
    near = upload(small, "a.csv", "코드\n".encode() + b"1\n" * 31).json()
    assert near["preview"]["problem"]["message"] == "데이터가 30행을 넘습니다."
    settings = {"mode": "roster", "keys": [KEY]}
    refs = {"left": {"source_id": near["id"]}, "right": {"source_id": near["id"]}}
    compared = small.post("/api/results", json={**refs, "settings": settings})
    assert compared.json()["error"]["code"] == "too_many_rows"


def test_엑셀_칸_수를_넘으면_알리고_CSV는_저장한다(small: TestClient) -> None:
    left, right = (
        {"source_id": upload(small, "a.csv", f"코드\n{rows}\n".encode()).json()["id"]}
        for rows in ("A\nB\nC", "D\nE\nF")
    )
    body = {"left": left, "right": right, "settings": {"mode": "roster", "keys": [KEY]}}
    result = small.post("/api/results", json=body).json()

    request = {"result_id": result["id"], "format": "xlsx"}
    error = small.post("/api/results/export", json=request)
    assert error.status_code == 413
    assert "5칸까지" in error.json()["error"]["message"]
    assert "CSV로 저장" in error.json()["error"]["solution"]
    assert small.post("/api/results/export", json={**request, "format": "csv"}).is_success


def test_바쁘면_파일을_받지_않고_원인과_해결_방법을_알린다(small: TestClient) -> None:
    worker = small.app.state.tallydesk.worker
    with worker.holding_file(), worker.holding_file(), worker.holding_file():
        response = upload(small, "a.csv", b"a\n1\n")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "server_busy"
    assert error["message"] and error["solution"]
    assert upload(small, "a.csv", b"a\n1\n").is_success
