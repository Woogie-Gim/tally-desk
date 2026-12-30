import datetime as dt
import io
import re
import zipfile
from decimal import Decimal

import msoffcrypto.format.ooxml
import pytest
from openpyxl import Workbook
from xlsx_helpers import make_xlsx

from app.readers import (
    ReadError,
    ReadErrorCode,
    ReadLimits,
    build_table,
    guess_header_row,
    inspect_file,
    read_sheet,
)


def error_code(filename: str, data: bytes) -> ReadErrorCode:
    with pytest.raises(ReadError) as error:
        read_sheet(filename, data)
    return error.value.code


def test_셀_형식별로_값을_읽는다() -> None:
    data = make_xlsx(
        ["사번", "금액", "단가", "입사일"],
        ["00123", 1000, 0.1 + 0.2, dt.datetime(2026, 1, 5)],
    )

    assert read_sheet("a.xlsx", data).rows[1].values == (
        "00123",
        Decimal("1000"),
        Decimal("0.3"),
        dt.datetime(2026, 1, 5),
    )


@pytest.mark.parametrize(
    ("number", "number_format", "expected"),
    [
        (123, "00000", "00123"),
        (1012345678, "000-0000-0000", "010-1234-5678"),
        (1234567890, r"000\-00\-00000", "123-45-67890"),
        (123, "0", Decimal(123)),
        (123, "#,##0", Decimal(123)),
    ],
)
def test_표시_형식으로_채운_앞자리_0을_보존한다(
    number: int, number_format: str, expected: object
) -> None:
    def edit(sheet) -> None:
        sheet["A2"].number_format = number_format

    data = make_xlsx(["사번"], [number], edit=edit)

    assert read_sheet("a.xlsx", data).rows[1].values == (expected,)


def test_제목_행이_위에_있으면_헤더_행을_찾는다() -> None:
    data = make_xlsx(
        ["2026년 1월 급여대장"],
        ["작성일", dt.datetime(2026, 1, 31), "작성자", "홍길동"],
        [],
        ["사번", "이름", "부서", "금액"],
        ["00123", "김하늘", "영업", 1000],
        edit=lambda sheet: sheet.merge_cells("A1:D1"),
    )
    sheet = read_sheet("a.xlsx", data)
    table = build_table(sheet)

    assert guess_header_row(sheet) == 4
    assert table.columns == ("사번", "이름", "부서", "금액")
    assert [row.number for row in table.rows] == [5]


def test_헤더_행을_직접_고를_수_있다() -> None:
    sheet = read_sheet("a.xlsx", make_xlsx(["가", "나"], ["다", "라"], ["마", "바"]))

    assert build_table(sheet).columns == ("가", "나")
    assert build_table(sheet, header_row=2).columns == ("다", "라")


def test_빈_열_이름과_중복_열_이름을_구분한다() -> None:
    table = build_table(
        read_sheet("a.xlsx", make_xlsx(["금액", None, "금액"], [1, 2, 3])), header_row=1
    )

    assert table.columns == ("금액", "열 B", "금액 (2)")


def test_세로로_병합한_셀은_아래_행에도_값을_채운다() -> None:
    def edit(sheet) -> None:
        sheet.merge_cells("A2:A4")

    data = make_xlsx(["부서", "이름"], ["영업", "가"], [None, "나"], [None, "다"], edit=edit)
    rows = read_sheet("a.xlsx", data).rows

    assert [row.values for row in rows[1:]] == [("영업", "가"), ("영업", "나"), ("영업", "다")]
    # 병합으로 채운 칸은 합계가 부풀지 않도록 따로 표시
    assert [row.filled for row in rows[1:]] == [frozenset(), {0}, {0}]


def test_병합된_두_줄_헤더는_아래_줄을_헤더로_쓴다() -> None:
    def edit(sheet) -> None:
        sheet.merge_cells("A1:A2")
        sheet.merge_cells("B1:C1")

    data = make_xlsx(["부서", "금액"], [None, "공급가", "세액"], ["영업", 100, 10], edit=edit)
    table = build_table(read_sheet("a.xlsx", data))

    assert table.columns == ("부서", "공급가", "세액")
    assert len(table.rows) == 1


def test_모든_칸이_병합된_아래_행은_별도_행으로_세지_않는다() -> None:
    def edit(sheet) -> None:
        sheet.merge_cells("A2:A3")
        sheet.merge_cells("B2:B3")

    data = make_xlsx(["사번", "이름"], ["001", "가"], [None, None], ["002", "나"], edit=edit)

    assert [row.number for row in read_sheet("a.xlsx", data).rows] == [1, 2, 4]


def test_시트_목록을_보고_고를_수_있다() -> None:
    workbook = Workbook()
    workbook.active.title = "1월"
    workbook.active.append(["가"])
    workbook.create_sheet("2월").append(["나"])
    buffer = io.BytesIO()
    workbook.save(buffer)

    assert inspect_file("a.xlsx", buffer.getvalue()).sheet_names == ("1월", "2월")
    assert read_sheet("a.xlsx", buffer.getvalue(), "2월").rows[0].values == ("나",)
    with pytest.raises(ReadError) as error:
        read_sheet("a.xlsx", buffer.getvalue(), "3월")
    assert error.value.code == ReadErrorCode.SHEET_NOT_FOUND


def test_빈_시트와_헤더만_있는_시트를_구분한다() -> None:
    assert error_code("a.xlsx", make_xlsx()) == ReadErrorCode.EMPTY_SHEET

    with pytest.raises(ReadError) as error:
        build_table(read_sheet("a.xlsx", make_xlsx(["사번", "이름"])))
    assert error.value.code == ReadErrorCode.NO_DATA_ROWS


def test_실제로_암호를_건_파일을_알려준다() -> None:
    encrypted = io.BytesIO()
    office_file = msoffcrypto.format.ooxml.OOXMLFile(io.BytesIO(make_xlsx(["가"])))
    office_file.encrypt("test-password", encrypted)

    assert error_code("a.xlsx", encrypted.getvalue()) == ReadErrorCode.ENCRYPTED_FILE


def test_손상_파일을_알려준다() -> None:
    data = make_xlsx(["사번", "이름"], ["00123", "김하늘"])

    assert error_code("a.xlsx", data[: len(data) // 2]) == ReadErrorCode.CORRUPT_FILE
    assert error_code("a.xlsx", b"PK\x03\x04garbage") == ReadErrorCode.CORRUPT_FILE
    assert error_code("a.xlsx", b"") == ReadErrorCode.CORRUPT_FILE


def test_시트_내용만_깨진_파일도_손상으로_알려준다() -> None:
    source = zipfile.ZipFile(io.BytesIO(make_xlsx(["사번"], ["1"])))
    broken = io.BytesIO()
    with zipfile.ZipFile(broken, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            target.writestr(name, content[:-30] if name.endswith("sheet1.xml") else content)

    assert error_code("a.xlsx", broken.getvalue()) == ReadErrorCode.CORRUPT_FILE


def test_확장자와_실제_형식이_다르면_거부한다() -> None:
    assert error_code("a.csv", make_xlsx(["가"])) == ReadErrorCode.FORMAT_MISMATCH
    assert error_code("a.xlsx", "사번,이름".encode()) == ReadErrorCode.CORRUPT_FILE
    assert error_code("a.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1") == (
        ReadErrorCode.UNSUPPORTED_FORMAT
    )
    assert error_code("a.txt", b"a") == ReadErrorCode.UNSUPPORTED_FORMAT


def test_엑셀이_아닌_zip은_손상으로_알려준다() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.txt", "a")

    assert error_code("a.xlsx", buffer.getvalue()) == ReadErrorCode.CORRUPT_FILE


def test_압축을_풀면_너무_큰_파일을_거부한다() -> None:
    with pytest.raises(ReadError) as error:
        read_sheet("a.xlsx", make_xlsx(["가"]), limits=ReadLimits(uncompressed_bytes=1000))

    assert error.value.code == ReadErrorCode.UNCOMPRESSED_TOO_LARGE


def test_계산된_값이_없는_수식은_위치를_남기고_계속_읽는다() -> None:
    data = make_xlsx(["사번", "금액", "합계"], ["1", 5, "=B2"], ["2", 6, "=B3"])

    sheet = read_sheet("a.xlsx", data)

    assert sheet.uncalculated == {2: (2, 3)}
    assert build_table(sheet).uncalculated == {"합계": (2, 3)}
    # 헤더로 쓴 행과 그 위의 수식은 데이터에 영향이 없음
    assert build_table(sheet, header_row=2).uncalculated == {"열 C": (3,)}


def test_모든_값이_계산되지_않은_수식이면_빈_시트가_아니라_수식_오류로_알려준다() -> None:
    assert error_code("a.xlsx", make_xlsx(["=1+2"])) == ReadErrorCode.FORMULA_NOT_CALCULATED


def test_시트_크기_정보가_잘못돼도_모든_셀을_읽는다() -> None:
    source = zipfile.ZipFile(io.BytesIO(make_xlsx(["가", "나"], ["1", "2"])))
    edited = io.BytesIO()
    with zipfile.ZipFile(edited, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name.endswith("sheet1.xml"):
                content, count = re.subn(rb'dimension ref="[^"]+"', b'dimension ref="A1"', content)
                assert count == 1
            target.writestr(name, content)

    assert read_sheet("a.xlsx", edited.getvalue()).rows[1].values == ("1", "2")
