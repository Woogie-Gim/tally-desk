import pytest

from app.readers import ReadError, ReadErrorCode, build_table, guess_header_row, read_sheet

CSV_TEXT = "사번,이름,금액\n00123,김하늘,1000\n123,이바다,\n"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp949"])
def test_인코딩이_달라도_같은_내용으로_읽는다(encoding: str) -> None:
    sheet = read_sheet("명단.csv", CSV_TEXT.encode(encoding))

    assert [row.values for row in sheet.rows] == [
        ("사번", "이름", "금액"),
        ("00123", "김하늘", "1000"),
        ("123", "이바다"),
    ]


def test_CP949_확장_한글도_읽는다() -> None:
    # 똠과 쀍은 EUC-KR에 없고 CP949에만 있는 글자
    sheet = read_sheet("a.csv", "이름\n똠쀍\n".encode("cp949"))

    assert sheet.rows[1].values == ("똠쀍",)


def test_빈_행은_건너뛰되_원본_행_번호는_유지한다() -> None:
    sheet = read_sheet("a.csv", b"a,b\n\n1,2\n,\n3,4\n")

    assert [row.number for row in sheet.rows] == [1, 3, 5]


def test_셀_안의_쉼표와_줄바꿈을_구분자로_보지_않는다() -> None:
    sheet = read_sheet("a.csv", b'a,b\r\n"1,000","x\r\ny"\r\n')

    assert sheet.rows[1].values == ("1,000", "x\r\ny")


def test_제목_행이_위에_있는_csv도_읽는다() -> None:
    sheet = read_sheet("a.csv", "1월 급여대장\n\n사번,이름\n00123,김하늘\n".encode())
    table = build_table(sheet)

    assert guess_header_row(sheet) == 3
    assert table.columns == ("사번", "이름")
    assert table.rows[0].values == ("00123", "김하늘")


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"", ReadErrorCode.EMPTY_SHEET),
        (b"\n , \n", ReadErrorCode.EMPTY_SHEET),
        (b"\xff\xff\xff", ReadErrorCode.UNKNOWN_ENCODING),
        ("이름\n".encode("utf-16"), ReadErrorCode.UNKNOWN_ENCODING),
        (b'a,b\n"1,2\n3,4\n', ReadErrorCode.CORRUPT_FILE),
    ],
)
def test_읽을_수_없는_csv는_원인을_구분한다(data: bytes, code: ReadErrorCode) -> None:
    with pytest.raises(ReadError) as error:
        read_sheet("a.csv", data)

    assert error.value.code == code
