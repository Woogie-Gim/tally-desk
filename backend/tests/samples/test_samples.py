"""샘플의 예상 건수와 금액. 비교 엔진으로 얻지 않고 샘플을 설계할 때 손으로 정한 값."""

import datetime as dt
import io
import re
from itertools import pairwise
from math import ceil

import pytest
from api_helpers import upload
from export_helpers import parse_csv, records, summary_values
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from openpyxl.workbook import Workbook

from app.templates import all_templates
from scripts.make_samples import MAKERS, SAMPLES, make_all

# 일치, 변경(합계 다름), 왼쪽만, 오른쪽만, 확인 필요, 데이터 문제 건수와 행 수
COUNTS = {
    "bank-ledger": (24, 0, 4, 2, 1, 1, 1),
    "stock-count": (27, 5, 2, 2, 0, 1, 3),
    "payroll": (20, 6, 2, 2, 0, 0, 0),
    "employees-accounts": (28, 0, 2, 3, 0, 1, 1),
    "price-list": (20, 8, 2, 3, 0, 0, 0),
    "applicants-submitters": (33, 0, 6, 2, 0, 1, 3),
    # 발주번호가 없는 행과 수량이 "검수중"인 행. 검수중인 발주의 나머지는 확인 필요
    "order-receipt": (13, 4, 2, 1, 1, 2, 2),
    "mall-settlement": (18, 3, 3, 2, 0, 0, 0),
}
ROWS = {
    "bank-ledger": (30, 28),
    "stock-count": (35, 36),
    "payroll": (28, 28),
    "employees-accounts": (30, 32),
    "price-list": (30, 31),
    "applicants-submitters": (40, 37),
    "order-receipt": (20, 35),
    "mall-settlement": (31, 27),
}
# 열마다 순 차이, 늘거나 오른쪽이 큰 금액, 줄거나 왼쪽이 큰 금액, 한쪽에만 있는 금액
MONEY = {
    "bank-ledger": {"입금액, 출금액 / 차변, 대변": [0, 0, 0, 331_250, 330_500, 880_000, 145_000]},
    "stock-count": {"전산수량 / 실사수량": [-12, 4, 16, 19, 13]},
    "payroll": {
        "기본급": [300_000, 300_000, 0, 5_700_000, 5_200_000],
        "연장수당": [20_000, 50_000, -30_000, 100_000, 0],
        "식대": [20_000, 20_000, 0, 400_000, 400_000],
        "공제액": [30_000, 30_000, 0, 780_000, 700_000],
        "실지급액": [310_000, 340_000, -30_000, 5_420_000, 4_900_000],
    },
    "employees-accounts": {},
    "price-list": {"단가": [4_230, 4_270, -40, 6_900, 19_000]},
    "applicants-submitters": {},
    "order-receipt": {"발주수량 / 입고수량": [-45, 10, 55, 140, 25]},
    "mall-settlement": {"정산금액 / 매출금액": [-3_500, 1_500, 5_000, 23_000, -15_000, 61_000]},
}
CATEGORIES = ("match", "changed", "left_only", "right_only", "review")


def run_sample(client: TestClient, template_id: str) -> dict:
    """체험하기 버튼과 같은 순서로 요청."""
    template = next(item for item in all_templates() if item.id == template_id)
    pair = client.post("/api/samples/load", json={"template_id": template_id}).json()
    body = {
        side: {
            "source_id": pair[side]["id"],
            "sheet": pair[side]["preview"]["sheet"],
            "header_row": pair[side]["preview"]["header_row"],
        }
        for side in ("left", "right")
    } | {"template_id": template_id}
    settings = client.post("/api/settings/suggest", json={**body, "mode": template.mode}).json()
    response = client.post("/api/results", json={**body, "settings": settings})
    assert response.status_code == 200, response.text
    return response.json()


def test_모든_템플릿에_샘플이_있고_예상값을_정해_두었다() -> None:
    ids = {template.id for template in all_templates()}
    assert ids == set(MAKERS) == set(COUNTS) == set(MONEY) == set(ROWS)


@pytest.mark.parametrize("template_id", MAKERS)
def test_샘플의_건수와_금액이_미리_정한_값과_같다(client: TestClient, template_id: str) -> None:
    result = run_sample(client, template_id)
    summary = result["summary"]
    *counts, issues, issue_rows = COUNTS[template_id]

    assert [summary["counts"].get(name, 0) for name in CATEGORIES] == counts
    assert summary["total"] == sum(counts)
    assert (summary["issues"], summary["issue_rows"]) == (issues, issue_rows)
    assert (summary["left_rows"], summary["right_rows"]) == ROWS[template_id]
    assert summary["partner_mismatches"] == (1 if template_id == "bank-ledger" else 0)
    money = {
        item["column"]: [float(line["value"]) for line in item["lines"]] for item in result["money"]
    }
    assert money == MONEY[template_id]
    unknown = [item["unknown"] for item in result["money"]]
    assert unknown == ([2] if template_id == "price-list" else [0] * len(unknown))


@pytest.mark.parametrize("template_id", MAKERS)
def test_샘플_결과를_저장한_파일도_미리_정한_값과_같다(
    client: TestClient, template_id: str
) -> None:
    result = run_sample(client, template_id)
    body = {"result_id": result["id"], "include_matches": True}
    names = result["categories"]
    *counts, _, issue_rows = COUNTS[template_id]

    xlsx = client.post("/api/results/export", json={**body, "format": "xlsx"})
    book = load_workbook(io.BytesIO(xlsx.content))
    rows = parse_csv(client.post("/api/results/export", json={**body, "format": "csv"}).content)
    for category, count in zip(CATEGORIES, counts, strict=True):
        name = names[category]
        assert len({row["번호"] for row in rows if row["분류"] == name}) == count
        assert (name in book.sheetnames) == (count > 0)
        if count and category != "review":
            assert len(records(book[name])) == count
    assert sum(row["분류"] == "데이터 문제" for row in rows) == issue_rows
    values = summary_values(book)
    assert values["전체"] == sum(counts)
    # 이름이 같은 줄이 열마다 있어 금액 열이 하나인 샘플만 견줌
    if len(result["money"]) == 1:
        (expected,) = MONEY[template_id].values()
        labels = [line["label"] for line in result["money"][0]["lines"]]
        assert [values[label] for label in labels] == expected


def test_급여_변경_시트의_차이를_더하면_미리_정한_값이_된다(client: TestClient) -> None:
    result = run_sample(client, "payroll")
    body = {"result_id": result["id"], "format": "xlsx"}
    book = load_workbook(io.BytesIO(client.post("/api/results/export", json=body).content))

    rows = records(book["변경"])

    for name, (net, *_) in MONEY["payroll"].items():
        assert sum(row[f"{name} 차이"] or 0 for row in rows) == net
    assert [row["사번"] for row in rows] == [
        "000004", "000009", "000013", "000017", "000020", "000024",
    ]  # fmt: skip


def load_saved(client: TestClient, template_id: str) -> tuple[dict, Workbook, list[dict[str, str]]]:
    result = run_sample(client, template_id)
    body = {"result_id": result["id"], "include_matches": True}
    xlsx = client.post("/api/results/export", json={**body, "format": "xlsx"})
    text = client.post("/api/results/export", json={**body, "format": "csv"})
    return result, load_workbook(io.BytesIO(xlsx.content)), parse_csv(text.content)


@pytest.mark.parametrize("template_id", MAKERS)
def test_샘플의_0시_날짜는_날짜만_실제_시각은_시각까지_보여준다(
    client: TestClient, template_id: str
) -> None:
    result, book, rows = load_saved(client, template_id)
    body = {"result_id": result["id"], "query": {"categories": list(CATEGORIES)}}
    screen = client.post("/api/results/items", json=body).text

    assert "00:00:00" not in screen
    assert not [value for row in rows for value in row.values() if "00:00:00" in value]
    timed = []
    for sheet in book.worksheets:
        for cell in (cell for row in sheet.iter_rows() for cell in row):
            assert "00:00:00" not in (cell.value if isinstance(cell.value, str) else "")
            if cell.is_date:
                has_time = cell.value.time() != dt.time()
                timed += [cell] if has_time and sheet.title != "요약" else []
                shown = "yyyy-mm-dd hh:mm:ss" if has_time else "yyyy-mm-dd"
                assert cell.number_format == shown
    # 제출일시에만 실제 시각이 있음
    assert bool(timed) == (template_id == "applicants-submitters")


@pytest.mark.parametrize("template_id", MAKERS)
def test_샘플의_이유는_줄을_바꾸고_요약은_세로_한_쪽에_맞춘다(
    client: TestClient, template_id: str
) -> None:
    _, book, _ = load_saved(client, template_id)

    for name in {"확인 필요", "데이터 문제"} & set(book.sheetnames):
        sheet = book[name]
        assert sheet["B1"].value == "이유"
        width = sheet.column_dimensions["B"].width
        for row in range(2, sheet.max_row + 1):
            cell = sheet.cell(row, 2)
            needed = sum(2 if ord(char) > 0x1100 else 1 for char in cell.value) / (width - 4)
            assert cell.alignment.wrap_text
            assert sheet.row_dimensions[row].height >= ceil(needed) * 16
    summary = book["요약"]
    assert summary.page_setup.orientation == "portrait"
    assert summary.sheet_properties.pageSetUpPr.fitToPage
    # 저장 파일에 없으면 엑셀 기본값인 한 쪽
    assert (summary.page_setup.fitToWidth or 1, summary.page_setup.fitToHeight or 1) == (1, 1)
    values = [cell for cell in summary["B"] if isinstance(cell.value, int | float | dt.datetime)]
    assert len(values) > 5
    assert {cell.alignment.horizontal for cell in values} == {"left"}


@pytest.mark.parametrize("template_id", MAKERS)
def test_샘플의_요약은_확인할_건수만_눈에_띄게_한다(client: TestClient, template_id: str) -> None:
    result, book, _ = load_saved(client, template_id)
    _, _, left, right, review, issues, _ = COUNTS[template_id]
    names = result["categories"]
    expected = {
        name
        for name, count in (
            (names["left_only"], left),
            (names["right_only"], right),
            (names["review"], review),
            ("데이터 문제 (전체에 넣지 않음)", issues),
        )
        if count
    }

    marked = [row for row in book["요약"].iter_rows() if row[0].fill.fgColor.rgb == "FFFCE4D6"]

    assert {row[0].value for row in marked} == expected
    assert all(cell.font.bold for row in marked for cell in row)


@pytest.mark.parametrize("template_id", MAKERS)
def test_샘플의_숫자와_날짜_오른쪽_글자는_들여쓴다(client: TestClient, template_id: str) -> None:
    _, book, _ = load_saved(client, template_id)

    checked = 0
    for sheet in book.worksheets[1:]:
        for row in sheet.iter_rows(min_row=2):
            for before, cell in pairwise(row):
                if before.data_type in ("n", "d") and before.value is not None:
                    if cell.data_type == "s":
                        checked += 1
                        assert cell.alignment.indent == 1, (sheet.title, cell.coordinate)
        # 가로 정렬이 빠지면 LibreOffice에서 들여쓰기가 보이지 않음. 제목 행도 함께 확인
        for row in sheet.iter_rows():
            for cell in row:
                if cell.alignment.indent:
                    assert cell.alignment.horizontal == "left", (sheet.title, cell.coordinate)
    assert checked


def test_샘플의_그_밖의_값도_금액에_쉼표를_넣는다(client: TestClient) -> None:
    _, book, rows = load_saved(client, "bank-ledger")

    notes = [row["그 밖의 값"] for row in records(book["확인 필요"])]
    assert notes[0] == "잔액: 14,654,250, 거래점: 가상지점"
    # 전표번호는 금액이 아니라 앞자리 0을 지킴
    assert notes[2] == "전표번호: 0027"
    assert notes[0] in [row["그 밖의 값"] for row in rows]


def cells(data: bytes) -> list:
    if not data.startswith(b"PK"):
        return [data]
    book = load_workbook(io.BytesIO(data))
    return [(s.title, list(s.iter_rows(values_only=True))) for s in book.worksheets]


def test_다시_만들어도_같고_저장소에_든_파일과_내용이_같다() -> None:
    made = make_all()

    assert made == make_all()
    stored = {path.relative_to(SAMPLES): path.read_bytes() for path in SAMPLES.rglob("*.*")}
    assert set(stored) == set(made)
    # 압축 결과는 파이썬 버전에 따라 달라 엑셀은 칸의 값으로 견줌
    for path, data in made.items():
        assert cells(stored[path]) == cells(data), path


def test_전화번호와_계좌와_주소는_가상임을_알_수_있다() -> None:
    text = "\n".join(
        str(value)
        for path, data in make_all().items()
        for value in (
            [data.decode("cp949" if not data.startswith(b"\xef") else "utf-8-sig")]
            if path.suffix == ".csv"
            else [v for _, rows in cells(data) for row in rows for v in row if v]
        )
    )

    phones = re.findall(r"01[016789]-?\d{3,4}-?\d{4}", text)
    assert phones
    assert all(phone.replace("-", "").startswith("0100000") for phone in phones)
    assert all(mail.endswith("@example.com") for mail in re.findall(r"\S+@\S+?\.\w+", text.lower()))
    assert "000-0000-000001" in text


def test_샘플_원본을_원래_이름으로_내려받아_그대로_올릴_수_있다(client: TestClient) -> None:
    for template in all_templates():
        for side in ("left", "right"):
            response = client.get(f"/api/samples/{template.id}/{side}")
            name = getattr(template, f"{side}_sample")
            assert response.status_code == 200
            assert "attachment" in response.headers["content-disposition"]
            info = upload(client, name, response.content).json()
            assert info["label"] == name
            assert info["preview"]["problem"] is None


@pytest.mark.parametrize("path", ["없음/left", "..%2Fapi/left", "bank-ledger/middle"])
def test_없는_샘플은_내려받을_수_없다(client: TestClient, path: str) -> None:
    assert client.get(f"/api/samples/{path}").status_code in (404, 422)
