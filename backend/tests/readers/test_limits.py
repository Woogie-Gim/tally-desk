import pytest
from xlsx_helpers import make_xlsx

from app.readers import ReadError, ReadErrorCode, build_table, read_sheet

MB = 1024 * 1024


def csv_with_rows(count: int, title: bytes = b"") -> bytes:
    return title + b"id,name\n" + b"1,a\n" * count


def test_데이터_5만_행까지_허용한다() -> None:
    data = csv_with_rows(50_000, title=b"title\n")

    assert len(build_table(read_sheet("a.csv", data)).rows) == 50_000


@pytest.mark.parametrize("count", [50_001, 60_000])
def test_데이터가_5만_행을_넘으면_거부한다(count: int) -> None:
    with pytest.raises(ReadError) as error:
        build_table(read_sheet("a.csv", csv_with_rows(count)))

    assert error.value.code == ReadErrorCode.TOO_MANY_ROWS


def test_파일_크기는_10MB까지_허용한다() -> None:
    data = b"a\n" + b"b" * 1000 + b"\n" * (10 * MB - 1002)

    assert len(data) == 10 * MB
    assert len(read_sheet("a.csv", data).rows) == 2
    with pytest.raises(ReadError) as error:
        read_sheet("a.csv", data + b"\n")
    assert error.value.code == ReadErrorCode.FILE_TOO_LARGE


def test_열은_200개까지_허용한다() -> None:
    assert len(read_sheet("a.xlsx", make_xlsx(["가"] * 200)).rows[0].values) == 200
    for name, data in [
        ("a.xlsx", make_xlsx(["가"] * 201)),
        ("a.csv", b",".join([b"a"] * 201)),
    ]:
        with pytest.raises(ReadError) as error:
            read_sheet(name, data)
        assert error.value.code == ReadErrorCode.TOO_MANY_COLUMNS
