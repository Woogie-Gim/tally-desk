import io
import re
import threading
import time
from urllib.parse import unquote

import pytest
from api_helpers import live_server, upload
from export_helpers import parse_csv, records, summary_values
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.store import MemoryStore

KEY = {"left": "코드", "right": "코드", "kind": "code"}
PRICE = {"left": "단가", "right": "단가", "kind": "amount"}
SINGLE = {"type": "single", "column": "단가"}
DATE = {"left": "일자", "right": "일자"}
LEFT = (
    "코드,일자,단가\nA,2026-01-05,100\nB,2026-01-06,200\nC,2026-01-07,300\nC,2026-01-07,300\n"
    "E,2026-01-20,40\nF,2026-01-21,-40\n,2026-01-22,7\nG,2026-01-22,미정\n"
)
RIGHT = "코드,일자,단가\nA,2026-01-05,100\nB,2026-01-06,250\nD,2026-01-09,9\nC,2026-01-07,300\n"
MODES = {
    "changes": {"keys": [KEY], "values": [PRICE]},
    "roster": {"keys": [KEY]},
    "amounts": {"amount": {"left": SINGLE, "right": SINGLE}, "date": DATE},
    "sums": {"keys": [KEY], "amount": {"left": SINGLE, "right": SINGLE}},
}


def compare(client, left: str, right: str, settings: dict) -> dict:
    refs = [
        {"source_id": upload(client, name, text.encode()).json()["id"]}
        for name, text in (("이전.csv", left), ("이후.csv", right))
    ]
    body = {"left": refs[0], "right": refs[1], "settings": settings}
    response = client.post("/api/results", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def export(client, result: dict, file_format: str, *, include_matches: bool = True):
    body = {
        "result_id": result["id"],
        "format": file_format,
        "include_matches": include_matches,
    }
    return client.post("/api/results/export", json=body)


@pytest.mark.parametrize("mode", MODES)
def test_화면의_건수와_금액이_저장한_파일과_같다(client: TestClient, mode: str) -> None:
    result = compare(client, LEFT, RIGHT, {"mode": mode, **MODES[mode]})
    book = load_workbook(io.BytesIO(export(client, result, "xlsx").content))
    rows = parse_csv(export(client, result, "csv").content)
    values = summary_values(book)
    summary, names = result["summary"], result["categories"]

    assert values["전체"] == summary["total"]
    for category, count in summary["counts"].items():
        name = names[category]
        assert values.get(name, 0) == count
        in_csv = {row["번호"] for row in rows if row["분류"] == name}
        assert len(in_csv) == count
        if count:
            sheet = records(book[name])
            in_sheet = {row["번호"] for row in sheet} if category == "review" else sheet
            assert len(in_sheet) == count
        else:
            assert name not in book.sheetnames
    issue_rows = [row for row in rows if row["분류"] == "데이터 문제"]
    assert len(issue_rows) == summary["issue_rows"] == len(records(book["데이터 문제"]))

    for money in result["money"]:
        for line in money["lines"]:
            assert values[line["label"]] == float(line["value"])


def test_저장_파일의_이름은_템플릿과_시각으로_정한다(client: TestClient) -> None:
    result = compare(client, LEFT, RIGHT, {"mode": "roster", **MODES["roster"]})

    response = export(client, result, "csv", include_matches=False)

    name = unquote(response.headers["content-disposition"].partition("UTF-8''")[2])
    assert re.fullmatch(r"tallydesk_명단대조_\d{8}_\d{6}\.csv", name)
    assert response.headers["cache-control"] == "no-store"
    assert "일치" not in {row["분류"] for row in parse_csv(response.content)}


def test_없는_결과와_모르는_형식은_알린다(client: TestClient) -> None:
    assert export(client, {"id": "없음"}, "csv").json()["error"]["code"] == "not_found"
    assert export(client, {"id": "없음"}, "pdf").status_code == 422


def test_5만_행을_저장하는_동안에도_상태_확인에_응답한다() -> None:
    settings = {"mode": "changes", **MODES["changes"]}
    columns = "코드,품명,일자,단가\n"
    left, right = (
        columns + "".join(f"P{i:06},품목{i},2026-01-05,{i + add}\n" for i in range(50_000))
        for add in (0, 1)
    )
    with live_server(MemoryStore(300 * 1024**2)) as client:
        result = compare(client, left, right, settings)
        assert result["summary"]["counts"]["changed"] == 50_000
        for file_format in ("xlsx", "csv"):
            done = []
            thread = threading.Thread(
                target=lambda: done.append(export(client, result, file_format))  # noqa: B023
            )
            thread.start()
            waits = []
            while thread.is_alive():
                started = time.monotonic()
                assert client.get("/api/health").status_code == 200
                waits.append(time.monotonic() - started)
                time.sleep(0.01)
            thread.join()
            assert done[0].status_code == 200
            assert len(waits) > 5
            assert max(waits) < 1
