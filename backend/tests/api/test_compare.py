import pytest
from api_helpers import upload
from conftest import FakeClock
from fastapi.testclient import TestClient
from xlsx_helpers import make_xlsx

from app import sources


def source(client: TestClient, text: str, encoding: str = "utf-8") -> dict:
    response = upload(client, "a.csv", text.encode(encoding))
    assert response.status_code == 200
    return {"source_id": response.json()["id"]}


def compare(client: TestClient, left: dict, right: dict, **settings) -> dict:
    response = client.post(
        "/api/results", json={"left": left, "right": right, "settings": settings}
    )
    assert response.status_code == 200, response.text
    return response.json()


KEY = {"left": "사번", "right": "사번", "kind": "code"}
PAY = {"left": "금액", "right": "금액", "kind": "amount"}
SINGLE = {"type": "single", "column": "금액"}


def test_템플릿_8종을_순서대로_돌려준다(client: TestClient) -> None:
    templates = client.get("/api/templates").json()

    assert len(templates) == 8
    assert templates[0] == {
        "id": "bank-ledger",
        "name": "통장과 장부",
        "description": "통장 거래 내역과 보통예금 장부를 금액과 날짜로 맞춥니다.",
        "mode": "amounts",
        "left_label": "통장",
        "right_label": "장부",
        "left_terms": ["입금", "출금"],
        "right_terms": ["차변", "대변"],
        "left_sample": "통장_거래내역_샘플.xlsx",
        "right_sample": "보통예금_장부_샘플.csv",
    }


def test_입출금_두_열_통장과_금액_한_열_장부를_추천_설정으로_대조한다(client: TestClient) -> None:
    bank = source(
        client,
        "거래일자,적요,입금액,출금액\n"
        '2026-01-05,한빛상사,"1,000",\n'
        "2026-01-06,누리마트,0,2000\n"
        "2026-01-07,홍길동,300,\n"
        "2026-01-08,이상,5,5\n"
        "2026-01-09,없음,,\n",
        "cp949",
    )
    book = source(
        client,
        "일자,거래처,금액\n2026.1.5,㈜한빛상사,1000\n2026.1.7,누리마트,(2000)\n"
        "2026.1.7,가온상회,300\n2026.1.9,새별,70\n",
    )
    body = {"left": bank, "right": book, "mode": "amounts", "template_id": "bank-ledger"}
    settings = client.post("/api/settings/suggest", json=body).json()

    assert settings["amount"] == {
        "left": {"type": "split", "deposit": "입금액", "withdrawal": "출금액"},
        "right": SINGLE,
    }
    result = compare(client, bank, book, **settings)

    assert result["summary"] == {
        "total": 4,
        "counts": {"match": 3, "changed": 0, "left_only": 0, "right_only": 1, "review": 0},
        "issue_rows": 2,
        "issues": 2,
        "left_rows": 5,
        "right_rows": 4,
        "partner_mismatches": 1,
    }
    ref = {"result_id": result["id"]}
    items = client.post("/api/results/items", json=ref).json()["items"]
    # 기본 순서는 확인할 항목부터
    assert [
        (i["category"], i["partner_mismatch"], [x["before"] for x in i["lines"]]) for i in items
    ] == [
        ("right_only", False, [""]),
        # 두 열이면 부호 대신 통장의 말을 붙임
        ("match", False, ["2026-01-05", "입금 1,000", "한빛상사"]),
        ("match", False, ["2026-01-06", "출금 2,000"]),
        ("match", True, ["2026-01-07", "입금 300", "홍길동"]),
    ]
    issues = client.post("/api/results/items", json={**ref, "query": {"issues": True}}).json()
    assert [(i["reason"], i["left_numbers"]) for i in issues["items"]] == [
        ("입금액, 출금액에 모두 금액이 있어 들어온 돈인지 나간 돈인지 알 수 없습니다.", [5]),
        ("입금액, 출금액에 적힌 금액이 없거나 0입니다.", [6]),
    ]
    # 입금과 출금 원본 값을 모두 보존
    detail = client.post("/api/results/detail", json={**ref, "issues": True, "index": 0}).json()
    assert detail["left"]["rows"] == [{"number": 5, "values": ["2026-01-08", "이상", "5", "5"]}]


def test_이전_설정을_보내면_사라진_열만_다시_추천한다(client: TestClient) -> None:
    before = source(client, "사번,이름,금액\n1,가,2\n")
    after = source(client, "사번,성명,금액\n1,가,2\n")
    body = {"left": after, "right": before, "mode": "changes"}
    previous = {
        "settings": {"mode": "changes", "keys": [KEY], "values": [{**PAY, "kind": "text"}]},
        "left_columns": ["사번", "이름", "금액"],
        "right_columns": ["사번", "이름", "금액"],
    }

    fresh = client.post("/api/settings/suggest", json=body).json()
    kept = client.post("/api/settings/suggest", json={**body, "previous": previous}).json()
    other = {**previous, "settings": {**previous["settings"], "mode": "roster"}}
    changed_mode = client.post("/api/settings/suggest", json={**body, "previous": other}).json()

    assert kept["values"] == [{**PAY, "kind": "text"}]
    assert changed_mode == fresh != kept


def test_설정만_바꿔_다시_비교해도_파일을_다시_읽지_않는다(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    left = source(client, "사번,금액\n1,-\n")
    right = source(client, "사번,금액\n1,0\n")
    monkeypatch.setattr(sources, "read_sheet", None)

    off = compare(client, left, right, mode="changes", keys=[KEY], values=[PAY])
    on = compare(
        client, left, right, mode="changes", keys=[KEY], values=[PAY], rules={"dash_zero": True}
    )

    assert (off["summary"]["counts"]["changed"], on["summary"]["counts"]["match"]) == (1, 1)


def test_계산값_없는_수식은_비교에_쓰는_열일_때만_막는다(client: TestClient) -> None:
    data = make_xlsx(["사번", "이름", "금액"], ["1", "가", "=1+1"])
    ref = {"source_id": upload(client, "a.xlsx", data).json()["id"]}
    name = {"left": "이름", "right": "이름", "kind": "text"}

    compare(client, ref, ref, mode="changes", keys=[KEY], values=[name])
    response = client.post(
        "/api/results",
        json={
            "left": ref,
            "right": ref,
            "settings": {"mode": "changes", "keys": [KEY], "values": [name, PAY]},
        },
    )

    error = response.json()["error"]
    assert (response.status_code, error["code"]) == (422, "invalid_settings")
    assert "금액 열의 2행" in error["message"]


@pytest.mark.parametrize(
    ("settings", "word"),
    [
        ({"mode": "changes", "values": [PAY]}, "기준 열"),
        ({"mode": "changes", "keys": [KEY]}, "비교할 열"),
        ({"mode": "roster"}, "기준 열"),
        ({"mode": "sums", "keys": [KEY]}, "금액 열"),
        ({"mode": "sums", "keys": [KEY], "amount": {"left": SINGLE}}, "금액 열"),
        ({"mode": "amounts", "amount": {"left": SINGLE, "right": SINGLE}}, "날짜 열"),
        ({"mode": "roster", "keys": [{**KEY, "left": "없는 열"}]}, "찾을 수 없습니다"),
        ({"mode": "roster", "keys": [KEY], "day_tolerance": -1}, "요청 내용"),
        ({"mode": "roster", "keys": [KEY], "amount_tolerance": "NaN"}, "요청 내용"),
    ],
)
def test_빠진_설정을_원인과_해결_방법으로_알린다(
    client: TestClient, settings: dict, word: str
) -> None:
    ref = source(client, "사번,금액\n1,2\n")

    response = client.post("/api/results", json={"left": ref, "right": ref, "settings": settings})

    assert response.status_code == 422
    assert word in response.json()["error"]["message"]
    assert response.json()["error"]["solution"]


def test_결과는_30분_뒤_만료되고_없는_결과와_구분된다(client: TestClient, clock: FakeClock) -> None:
    ref = source(client, "사번\n1\n")
    result = compare(client, ref, ref, mode="roster", keys=[KEY])
    paths = ("summary", "items", "detail")

    def statuses(result_id: str) -> list[int]:
        body = {"result_id": result_id, "index": 0}
        return [client.post(f"/api/results/{path}", json=body).status_code for path in paths]

    assert statuses(result["id"]) == [200, 200, 200]
    # 파일 ID로 결과를 조회할 수 없음
    assert statuses(ref["source_id"]) == statuses("unknown") == [404, 404, 404]
    clock.now = 30 * 60
    assert statuses(result["id"]) == [410, 410, 410]


def test_결과를_지울_수_있다(client: TestClient) -> None:
    ref = source(client, "사번\n1\n")
    body = {"result_id": compare(client, ref, ref, mode="roster", keys=[KEY])["id"]}

    assert client.post("/api/results/discard", json=body).status_code == 204
    assert client.post("/api/results/summary", json=body).status_code == 404


def test_만료된_파일로는_비교할_수_없다(client: TestClient, clock: FakeClock) -> None:
    ref = source(client, "사번\n1\n")
    clock.now = 30 * 60

    response = client.post(
        "/api/results",
        json={"left": ref, "right": ref, "settings": {"mode": "roster", "keys": [KEY]}},
    )

    assert (response.status_code, response.json()["error"]["code"]) == (410, "expired")
