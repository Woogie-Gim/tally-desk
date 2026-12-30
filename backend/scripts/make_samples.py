"""체험용 샘플 파일을 만듦. 같은 코드로 실행하면 항상 같은 파일이 나옴.

backend 폴더에서 실행: uv run python -m scripts.make_samples

사람, 회사, 계좌, 전화번호는 모두 지어낸 값. 예상 건수와 금액은 tests/samples에 손으로 적어 둠.
"""

import csv
import datetime as dt
import io
from collections.abc import Callable, Sequence
from pathlib import Path

import xlsxwriter

SAMPLES = Path(__file__).parent.parent / "app" / "samples"
# 만든 시각을 고정해야 실행할 때마다 같은 파일이 나옴
CREATED = dt.datetime(2026, 1, 31)  # noqa: DTZ001

type Value = str | int | dt.date | None
type Rows = list[Sequence[Value]]

FAMILY = "김이박최정강조윤장임"
GIVEN = ("가상", "예시", "샘플", "견본")
PEOPLE = [family + given for given in GIVEN for family in FAMILY]
DEPARTMENTS = ("가상영업팀", "예시총무팀", "샘플생산팀", "견본물류팀")


def day(number: int, month: int = 1) -> dt.date:
    return dt.date(2026, month, number)


def to_xlsx(rows: Rows, *, sheet: str, header: int = 1, widths: Sequence[int] = ()) -> bytes:
    """header는 제목 행의 위치. 그 위는 파일 제목과 안내."""
    buffer = io.BytesIO()
    with xlsxwriter.Workbook(buffer, {"in_memory": True}) as book:
        book.set_properties({"title": "TallyDesk 가상 샘플", "created": CREATED})
        page = book.add_worksheet(sheet)
        title = book.add_format({"bold": True, "bg_color": "#DCE6F1", "border": 1})
        number = book.add_format({"num_format": "#,##0"})
        date = book.add_format({"num_format": "yyyy-mm-dd"})
        top = book.add_format({"bold": True, "font_size": 14})
        for y, row in enumerate(rows):
            for x, value in enumerate(row):
                if value is None:
                    continue
                if y == header - 1:
                    page.write_string(y, x, str(value), title)
                elif isinstance(value, str):
                    page.write_string(y, x, value, top if y == 0 and header > 1 else None)
                elif isinstance(value, int):
                    page.write_number(y, x, value, number)
                else:
                    page.write_datetime(y, x, value, date)
        for x, width in enumerate(widths):
            page.set_column(x, x, width)
        page.freeze_panes(header, 0)
    return buffer.getvalue()


def to_csv(rows: Rows, encoding: str) -> bytes:
    buffer = io.StringIO(newline="")
    csv.writer(buffer).writerows(rows)
    return buffer.getvalue().encode(encoding)


def bank_ledger() -> tuple[bytes, bytes]:
    # 통장 날짜, 장부 날짜, 들어온 돈이면 양수, 통장 적요, 장부 거래처
    matched = [
        (2, 2, 1_200_000, "(주)가상상사", "㈜가상상사"),
        (2, 3, -350_000, "예시물산", "예시물산"),
        (5, 5, 845_000, "샘플유통", "샘플유통(주)"),
        (5, 5, -77_000, "가상통신요금", "가상통신요금"),
        (6, 6, 2_310_000, "주식회사 견본전자", "(주)견본전자"),
        (7, 8, -1_450_000, "예시건물관리", "예시건물관리"),
        (8, 8, 96_000, "김가상", "김가상"),
        (8, 9, -128_000, "샘플문구", "샘플문구"),
        (9, 9, 540_000, "가상디자인", "가상 디자인"),
        (12, 12, -2_800_000, "예시산업", "예시산업(주)"),
        (12, 14, 675_000, "모형상회", "모형상회"),
        (13, 13, -43_500, "가상택배", "가상택배"),
        (14, 14, 1_980_000, "샘플건설", "(주)샘플건설"),
        (15, 15, -612_000, "가상보험", "가상보험"),
        (15, 16, 264_000, "견본식품", "견본식품"),
        # 금액과 날짜는 맞지만 거래처명이 전혀 다름
        (16, 16, 418_000, "이예시", "모형테크"),
        (19, 19, -89_000, "예시주유소", "예시주유소"),
        (20, 20, 3_300_000, "(주)가상상사", "가상상사"),
        (21, 21, -5_600_000, "급여이체", "급여이체"),
        (22, 23, 158_000, "샘플서점", "샘플서점"),
        (23, 23, -237_000, "가상전기", "가상전기"),
        (26, 26, 720_000, "견본무역", "견본무역㈜"),
        (27, 27, -66_000, "예시정수기", "예시정수기"),
        (28, 29, 1_045_000, "모형출판", "모형출판"),
    ]
    bank_only = [
        (10, 330_000, "모형기획"),
        (17, -330_000, "가상렌탈"),
        (25, 1_250, "예금이자"),
        (26, -500, "이체수수료"),
    ]
    # 같은 날 같은 거래처의 같은 금액 두 건인데 장부에는 한 건
    twice = [(30, 55_000, "가상카페"), (30, 55_000, "가상카페")]
    entries = [(a, amount, name) for a, _, amount, name, _ in matched]
    entries = sorted([*entries, *bank_only, *twice], key=lambda entry: entry[0])
    balance = 12_500_000
    bank: Rows = [
        ["가상은행 거래내역 조회"],
        ["예금주: (주)가상상사, 계좌번호: 000-0000-000001"],
        ["조회 기간: 2026-01-01부터 2026-01-31까지 (체험용 가상 자료)"],
        [],
        ["거래일자", "적요", "입금액", "출금액", "잔액", "거래점"],
    ]
    for date, amount, name in entries:
        balance += amount
        money = (amount, None) if amount > 0 else (None, -amount)
        bank.append([day(date), name, *money, balance, "가상지점"])

    book_rows = [(b, amount, name) for _, b, amount, _, name in matched]
    book_rows += [
        (11, 880_000, "예시상사"),
        (18, -145_000, "샘플식당"),
        (30, 55_000, "가상카페"),
        (31, 0, "견본용역"),
    ]
    book_rows.sort(key=lambda entry: entry[0])
    ledger: Rows = [["전표일자", "전표번호", "거래처명", "차변", "대변", "비고"]]
    for index, (date, amount, name) in enumerate(book_rows, start=1):
        money = (f"{amount:,}" if amount > 0 else "", f"{-amount:,}" if amount < 0 else "")
        note = "금액 미입력" if amount == 0 else ""
        ledger.append([f"2026.{1:02}.{date:02}", f"{index:04}", name, *money, note])
    return (
        to_xlsx(bank, sheet="거래내역", header=5, widths=(12, 20, 13, 13, 14, 10)),
        to_csv(ledger, "utf-8-sig"),
    )


ITEMS = (
    "볼펜", "샤프", "지우개", "형광펜", "연필", "자", "가위", "풀", "테이프", "메모지",
    "복사용지", "파일철", "클립", "스테이플러", "계산기", "봉투", "라벨지", "수정액", "명함첩",
    "건전지", "멀티탭", "마우스", "키보드", "모니터받침", "케이블", "장갑", "마스크", "물티슈",
    "종이컵", "쓰레기봉투", "박스", "완충재", "노끈",
)  # fmt: skip


def stock_count() -> tuple[bytes, bytes]:
    differences = {3: 3, 8: -2, 14: -10, 21: 1, 27: -4}
    warehouses = ("A창고", "B창고")
    system: Rows = [["품번", "품명", "창고", "단위", "전산수량"]]
    counted: Rows = [["2026년 1월 말 재고 실사표 (체험용 가상 자료)"], []]
    counted.append(["품번", "품명", "창고", "실사수량", "실사자"])
    # 32개 품목은 양쪽에 있고 그중 5개는 수량이 다름
    for index, name in enumerate(ITEMS[:32], start=1):
        code, place, quantity = f"{index:05}", warehouses[index % 2], 20 + index * 7
        system.append([code, f"가상 {name}", place, "EA", f"{quantity:,}"])
        shown = f"가상  {name}" if index % 9 == 0 else f"가상 {name}"
        real = quantity + differences.get(index, 0)
        counted.append([code, shown, place, real, PEOPLE[index % 3]])
    system.append(["00101", "가상 단종 볼펜", "A창고", "EA", "12"])
    system.append(["00102", "가상 단종 노트", "B창고", "EA", "7"])
    counted.append(["00201", "가상 신규 노트", "A창고", 5, PEOPLE[0]])
    counted.append(["00202", "가상 신규 파일", "B창고", 8, PEOPLE[1]])
    # 한 품목을 두 번 적어 어느 쪽이 맞는지 정할 수 없음
    system.append(["00300", "가상 노끈", "B창고", "EA", "40"])
    counted.append(["00300", "가상 노끈", "B창고", 25, PEOPLE[1]])
    counted.append(["00300", "가상 노끈", "B창고", 15, PEOPLE[2]])
    return (
        to_csv(system, "cp949"),
        to_xlsx(counted, sheet="실사", header=3, widths=(10, 22, 10, 10, 10)),
    )


def payroll() -> tuple[bytes, bytes]:
    header = [
        "사번", "성명", "부서", "직급", "기본급", "연장수당", "식대", "공제액", "실지급액",
    ]  # fmt: skip
    grades = ("사원", "대리", "과장", "차장")

    def line(number: int, department: str, grade: str, *money: int) -> list[Value]:
        base, extra, meal, minus = money
        name = PEOPLE[number - 1]
        total = base + extra + meal - minus
        return [f"{number:06}", name, department, grade, base, extra, meal, minus, total]

    before: Rows = [["2025년 12월 급여대장 (체험용 가상 자료)"], [], header]
    after: Rows = [["2026년 1월 급여대장 (체험용 가상 자료)"], [], header]
    for number in range(1, 27):
        department, grade = DEPARTMENTS[number % 4], grades[number % 3]
        base = 2_400_000 + number * 50_000
        old = [base, (number % 5) * 40_000, 200_000, base // 10]
        new = list(old)
        new_department, new_grade = department, grade
        match number:
            case 4:
                new[0] += 300_000
                new[3] += 30_000
            case 9:
                new[1] += 50_000
            case 13:
                new[1] -= 30_000
            case 17:
                new[2] += 20_000
            case 20:
                new_department = "견본기획팀"
            case 24:
                new_grade = "차장"
        before.append(line(number, department, grade, *old))
        after.append(line(number, new_department, new_grade, *new))
    # 퇴사 두 명과 입사 두 명
    before.append(line(27, DEPARTMENTS[0], "과장", 3_000_000, 0, 200_000, 380_000))
    before.append(line(28, DEPARTMENTS[1], "대리", 2_700_000, 100_000, 200_000, 400_000))
    after.append(line(29, DEPARTMENTS[2], "사원", 2_600_000, 0, 200_000, 350_000))
    after.append(line(30, DEPARTMENTS[3], "사원", 2_600_000, 0, 200_000, 350_000))
    widths = (10, 10, 13, 8, 12, 12, 10, 12, 12)
    return (
        to_xlsx(before, sheet="12월", header=3, widths=widths),
        to_xlsx(after, sheet="1월", header=3, widths=widths),
    )


def employees_accounts() -> tuple[bytes, bytes]:
    staff: Rows = [["사번", "성명", "부서", "이메일", "입사일"]]
    accounts: Rows = [["계정ID", "사번", "사용자명", "이메일", "마지막 접속일", "상태"]]
    for number in range(1, 31):
        mail = f"user{number:03}@example.com"
        joined = dt.date(2015 + number % 10, number % 12 + 1, number % 27 + 1)
        staff.append([f"{number:05}", PEOPLE[number - 1], DEPARTMENTS[number % 4], mail, joined])
        # 새로 온 두 명은 계정이 아직 없음
        if number <= 28:
            shown = mail.upper() if number % 7 == 0 else mail
            code = f" {number:05} " if number % 10 == 0 else f"{number:05}"
            login = f"2026.01.{number:02}"
            accounts.append([f"user{number:03}", code, PEOPLE[number - 1], shown, login, "사용"])
    # 명단에 없는 사람의 계정. 퇴사자 계정일 수 있음
    for number in (31, 32, 33):
        mail = f"user{number:03}@example.com"
        old = f"2025.11.{number - 20:02}"
        accounts.append([f"user{number:03}", f"{number:05}", PEOPLE[number], mail, old, "사용"])
    accounts.append(["shared01", "", "공용계정", "shared01@example.com", "2026.01.30", "사용"])
    return (
        to_xlsx(staff, sheet="재직자", widths=(9, 10, 13, 24, 12)),
        to_csv(accounts, "utf-8-sig"),
    )


def price_list() -> tuple[bytes, bytes]:
    # 바뀐 품목의 이전 단가와 새 단가
    changed: dict[int, tuple[int | None, int | None]] = {
        2: (1000, 1100),
        5: (2500, 2750),
        9: (12_000, 12_600),
        12: (800, 760),
        16: (0, 3000),
        19: (None, 1500),
        23: (5000, None),
        27: (3200, 3520),
    }
    header = ["품목코드", "품목명", "규격", "단가", "비고"]
    old: Rows = [["2025년 단가표 (체험용 가상 자료)"], [], header]
    new: Rows = [["2026년 단가표 (체험용 가상 자료)"], [], header]
    for index, name in enumerate(ITEMS[:28], start=1):
        same = 500 + index * 250
        before, after = changed.get(index, (same, same))
        size = "대" if index % 2 else "소"
        # 같은 단가를 한쪽만 글자로 적은 품목
        shown = f"{after:,}원" if index % 6 == 0 and index not in changed else after
        old.append([f"0{index:03}", f"견본 {name}", size, before, None])
        new.append([f"0{index:03}", f"견본 {name}", size, shown, None])
    old.append(["0901", "견본 단종 봉투", "대", 4500, "단종 예정"])
    old.append(["0902", "견본 단종 라벨", "소", 2400, "단종 예정"])
    new.append(["0951", "견본 신규 용지", "대", 3000, "신규"])
    new.append(["0952", "견본 신규 파일", "대", 7000, "신규"])
    new.append(["0953", "견본 신규 상자", "소", 9000, "신규"])
    widths = (10, 20, 8, 10, 12)
    return (
        to_xlsx(old, sheet="단가표", header=3, widths=widths),
        to_xlsx(new, sheet="단가표", header=3, widths=widths),
    )


def applicants_submitters() -> tuple[bytes, bytes]:
    applied: Rows = [["접수번호", "성명", "연락처", "이메일", "신청일"]]
    submitted: Rows = [["접수번호", "성명", "연락처", "파일명", "제출일시"]]
    # 신청만 하고 제출하지 않은 여섯 명
    missing = {4, 11, 18, 23, 31, 38}
    for number in range(1, 41):
        name, phone = PEOPLE[number - 1], f"010-0000-{number:04}"
        date = f"2026-01-{(number - 1) // 4 + 5:02}"
        applied.append([f"{number:04}", name, phone, f"apply{number:03}@example.com", date])
        if number in missing:
            continue
        shown = phone.replace("-", "") if number % 5 == 0 else phone
        time = f"2026-01-{number % 7 + 20:02} {9 + number % 9:02}:{number:02}"
        submitted.append([f"{number:04}", name, shown, f"과제_{number:04}.pdf", time])
        # 같은 사람이 고쳐서 두 번 제출
        if number == 26:
            again = "2026-01-27 18:00"
            submitted.append([f"{number:04}", name, shown, f"과제_{number:04}_수정.pdf", again])
    for number in (101, 102):
        phone = f"010-0000-{number:04}"
        name = f"가상방문{number - 100}"
        file_name = f"과제_{number:04}.pdf"
        submitted.append([f"{number:04}", name, phone, file_name, "2026-01-26 10:00"])
    return to_csv(applied, "utf-8-sig"), to_csv(submitted, "cp949")


def order_receipt() -> tuple[bytes, bytes]:
    # 발주 수량과 들어온 수량. 여러 개면 나눠 들어옴
    orders: list[tuple[int, list[int | str]]] = [
        (100, [60, 40]),
        (50, [50]),
        (240, [100, 100, 40]),
        (30, [30]),
        (80, [50, 30]),
        (200, [120, 60]),
        (75, [75]),
        (120, [40, 40, 40]),
        (60, [55]),
        (90, [45, 45]),
        (150, [150]),
        (300, [100, 170]),
        (45, [20, 25]),
        (110, [60, 60]),
        (500, [250, 250]),
        (65, [65]),
        (180, [90, 60, 30]),
        (100, []),
        (40, []),
        (70, [30, "검수중"]),
    ]
    companies = ("(주)가상상사", "예시물산", "샘플유통", "견본전자")
    ordered: Rows = [["2026년 1월 발주 현황 (체험용 가상 자료)"], []]
    ordered.append(["발주번호", "발주일", "거래처명", "품명", "발주수량"])
    received: Rows = [["입고일", "발주번호", "품명", "입고수량", "담당자"]]
    arrivals: list[tuple[int, Sequence[Value]]] = []
    for index, (quantity, parts) in enumerate(orders, start=1):
        number, name = f"PO-2601-{index:03}", f"가상 {ITEMS[index]}"
        ordered.append([number, day(index % 9 + 2), companies[index % 4], name, quantity])
        for turn, part in enumerate(parts):
            date = index % 9 + 8 + turn * 5
            shown = f"{part:,}" if isinstance(part, int) else part
            row = [f"2026-01-{date:02}", number, name, shown, PEOPLE[index % 4]]
            arrivals.append((date, row))
    arrivals.append((21, ["2026-01-21", "PO-2512-099", "가상 이월품", "25", PEOPLE[0]]))
    arrivals.append((22, ["2026-01-22", "", "가상 미확인품", "10", PEOPLE[1]]))
    received += [row for _, row in sorted(arrivals, key=lambda arrival: arrival[0])]
    return (
        to_xlsx(ordered, sheet="발주", header=3, widths=(14, 12, 16, 18, 10)),
        to_csv(received, "utf-8-sig"),
    )


def mall_settlement() -> tuple[bytes, bytes]:
    # 주문마다 정산서에 나온 금액들과 자체 매출에 적은 금액들
    orders: list[tuple[list[int], list[int]]] = [
        ([15_900], [15_900]),
        ([42_000, -2_000], [40_000]),
        ([28_500], [28_500]),
        ([9_900], [9_900]),
        ([33_000], [18_000, 15_000]),
        ([51_200], [51_200]),
        ([24_000, 3_000], [28_200]),
        ([17_600], [17_600]),
        ([60_000, -5_000], [55_000]),
        ([12_800], [12_800]),
        ([45_000], [30_000, 15_000]),
        ([8_700], [8_700]),
        ([39_000, 2_500], [41_800]),
        ([22_400], [22_400]),
        ([70_000, -10_000], [60_000]),
        ([19_900], [19_900]),
        ([54_000], [27_000, 27_000]),
        ([13_300], [13_300]),
        ([50_000, -3_000], [42_000]),
        ([36_500, 2_500], [39_000]),
        ([48_000], [24_000, 24_000]),
        # 지난달 주문이 이번 정산서에만 나온 것과 환불
        ([15_000], []),
        ([8_000], []),
        ([-15_000], []),
        # 아직 정산되지 않은 주문
        ([], [36_000]),
        ([], [25_000]),
    ]
    settled: Rows = [["주문번호", "정산일", "상품명", "구분", "정산금액"]]
    sales: Rows = [["2026년 1월 자체 매출 (체험용 가상 자료)"], []]
    sales.append(["주문번호", "주문일", "상품명", "매출금액", "주문자"])
    for index, (left, right) in enumerate(orders, start=1):
        number, name = f"20260{100 + index}-{index:06}", f"가상 {ITEMS[index]} 세트"
        for turn, amount in enumerate(left):
            kind = "환불" if amount < 0 else "추가" if turn else "판매"
            shown = f"{amount:,}"
            settled.append([number, f"2026.01.{index + 3:02}", name, kind, shown])
        for amount in right:
            sales.append([number, day(index), name, amount, PEOPLE[index]])
    return (
        to_csv(settled, "cp949"),
        to_xlsx(sales, sheet="매출", header=3, widths=(18, 12, 20, 12, 10)),
    )


MAKERS: dict[str, Callable[[], tuple[bytes, bytes]]] = {
    "bank-ledger": bank_ledger,
    "stock-count": stock_count,
    "payroll": payroll,
    "employees-accounts": employees_accounts,
    "price-list": price_list,
    "applicants-submitters": applicants_submitters,
    "order-receipt": order_receipt,
    "mall-settlement": mall_settlement,
}


def file_path(template_id: str, side: str, data: bytes) -> Path:
    # xlsx는 zip 형식
    extension = "xlsx" if data.startswith(b"PK") else "csv"
    return Path(template_id) / f"{side}.{extension}"


def make_all() -> dict[Path, bytes]:
    return {
        file_path(template_id, side, data): data
        for template_id, make in MAKERS.items()
        for side, data in zip(("left", "right"), make(), strict=True)
    }


def main() -> None:
    for path, data in make_all().items():
        target = SAMPLES / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print(path.as_posix(), f"{len(data):,}바이트")


if __name__ == "__main__":
    main()
