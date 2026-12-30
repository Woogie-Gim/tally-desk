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
        "left_rows": 5,
        "right_rows": 4,
        "partner_mismatches": 1,
    }
    items = client.get(f"/api/results/{result['id']}/items").json()["items"]
    assert [
        (i["category"], i["left_amount"], i["day_diff"], i["partner_mismatch"]) for i in items
    ] == [
        ("match", "1000", 0, False),
        ("match", "-2000", 1, False),
        ("match", "300", 0, True),
        ("right_only", None, None, False),
    ]
    issues = client.get(f"/api/results/{result['id']}/issues").json()["issues"]
    # 입금과 출금 원본 값을 모두 보존
    assert [(i["code"], i["left_columns"], i["left_rows"]) for i in issues] == [
        (
            "both_amounts",
            ["입금액", "출금액"],
            [{"number": 5, "values": ["2026-01-08", "이상", "5", "5"]}],
        ),
        (
            "no_amount",
            ["입금액", "출금액"],
            [{"number": 6, "values": ["2026-01-09", "없음", "", ""]}],
        ),
    ]


def test_변경_비교_결과를_분류와_쪽으로_나눠_조회한다(client: TestClient) -> None:
    left = source(client, "사번,금액\n00123,100\n123,200\n002,5\n001,7\n")
    right = source(client, "사번,금액\n00123,150\n123,200\n002,6\n003,7\n")

    result = compare(client, left, right, mode="changes", keys=[KEY], values=[PAY])
    url = f"/api/results/{result['id']}"

    assert result["summary"]["counts"] == {
        "match": 1,
        "changed": 2,
        "left_only": 1,
        "right_only": 1,
        "review": 0,
    }
    assert client.get(url).json() == result
    page = client.get(
        f"{url}/items", params={"category": "changed", "offset": 1, "limit": 1}
    ).json()
    assert page["total"] == 2
    assert page["items"][0]["changes"] == [
        {
            "left_column": "금액",
            "right_column": "금액",
            "before": "5",
            "after": "6",
            "amount_diff": "1",
        }
    ]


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
    url = f"/api/results/{result['id']}"

    # 파일 ID로 결과를 조회할 수 없음
    assert client.get(f"/api/results/{ref['source_id']}").status_code == 404
    assert client.get("/api/results/unknown").status_code == 404
    clock.now = 30 * 60
    for path in ("", "/items", "/issues"):
        assert client.get(url + path).status_code == 410


def test_결과를_지울_수_있다(client: TestClient) -> None:
    ref = source(client, "사번\n1\n")
    result = compare(client, ref, ref, mode="roster", keys=[KEY])

    assert client.delete(f"/api/results/{result['id']}").status_code == 204
    assert client.get(f"/api/results/{result['id']}").status_code == 404


def test_만료된_파일로는_비교할_수_없다(client: TestClient, clock: FakeClock) -> None:
    ref = source(client, "사번\n1\n")
    clock.now = 30 * 60

    response = client.post(
        "/api/results",
        json={"left": ref, "right": ref, "settings": {"mode": "roster", "keys": [KEY]}},
    )

    assert (response.status_code, response.json()["error"]["code"]) == (410, "expired")
