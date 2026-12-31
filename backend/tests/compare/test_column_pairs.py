"""열 짝짓기의 계산을 줄여도 결과가 같은지와 긴 이름의 처리 시간."""

import random
import time
from pathlib import Path

import pytest

from app.compare import columns
from app.compare.columns import MIN_COLUMN_SIMILARITY, column_name_key, suggest_column_pairs
from app.compare.models import CompareMode
from app.compare.similarity import similarity
from app.readers import build_table, read_sheet
from app.table import Row, Table
from app.templates import all_templates
from app.templates.suggest import suggest_settings

SAMPLES = Path(columns.__file__).parents[1] / "samples"


def names_table(names: list[str]) -> Table:
    return Table(tuple(names), (Row(2, ("값",) * len(names)),))


def names_of(pairs) -> list[tuple[str, str]]:
    return [(pair.left, pair.right) for pair in pairs]


def full_search(left: tuple[str, ...], right: tuple[str, ...]) -> list[tuple[str, str]]:
    """줄이기 전의 방법. 모든 쌍의 유사도를 구해 높은 순서로 고름."""

    def score(a: str, b: str) -> float:
        if a == b:
            # 원래 글자가 같은 열은 띄어쓰기만 다른 열보다 먼저
            return 2
        a, b = column_name_key(a), column_name_key(b)
        if not a or not b:
            return 0
        value = similarity(a, b)
        inside = min(len(a), len(b)) >= 2 and (a in b or b in a)
        return max(value, MIN_COLUMN_SIMILARITY) if inside else value

    scored = sorted((-score(a, b), i, j) for i, a in enumerate(left) for j, b in enumerate(right))
    found: dict[int, int] = {}
    for negative, i, j in scored:
        if -negative >= MIN_COLUMN_SIMILARITY and i not in found and j not in found.values():
            found[i] = j
    return [(left[i], right[j]) for i, j in sorted(found.items())]


@pytest.mark.parametrize("template", all_templates(), ids=lambda template: template.id)
def test_샘플의_열은_줄이기_전과_똑같이_짝짓는다(template) -> None:
    left, right = (
        build_table(read_sheet(path.name, path.read_bytes()))
        for side in ("left", "right")
        for path in (SAMPLES / template.id).glob(f"{side}.*")
    )

    pairs = names_of(suggest_column_pairs(left, right))

    assert pairs == full_search(left.columns, right.columns)


def test_평소_길이의_이름은_모든_쌍을_계산한_결과와_같다() -> None:
    words = "금액 일자 거래 처명 번호 사번 수량 단가 입금 출금 이름 합계 월 1 2 3 (원) _".split()
    pick = random.Random(7)  # noqa: S311
    for _ in range(200):
        left, right = (
            list(
                dict.fromkeys("".join(pick.choices(words, k=pick.randint(1, 5))) for _ in "a" * 20)
            )
            for _ in range(2)
        )
        found = names_of(suggest_column_pairs(names_table(left), names_table(right)))
        assert found == full_search(tuple(left), tuple(right))


def test_같은_이름은_유사도를_구하지_않는다(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: object) -> float:
        raise AssertionError("유사도를 계산함")

    monkeypatch.setattr(columns, "similarity", refuse)
    left = names_table(["금 액", "금액", "거래처", "%"])
    right = names_table(["%", "금액", "거래 처", "금(액)"])

    assert names_of(suggest_column_pairs(left, right)) == [
        ("금 액", "금(액)"),
        ("금액", "금액"),
        ("거래처", "거래 처"),
        ("%", "%"),
    ]


def test_앞부분이_같은_긴_이름은_끝이_비슷한_열과_짝짓고_전체_이름을_돌려준다() -> None:
    question = (
        "가상 만족도 조사에서 다음 항목에 얼마나 만족하셨는지 다섯 단계 가운데 하나로 골라 주세요 "
    )
    left = names_table([question + "배송 속도", question + "상담 태도"])
    right = names_table([question + "직원의 상담 태도", question + "전체 배송 속도"])

    assert names_of(suggest_column_pairs(left, right)) == [
        (question + "배송 속도", question + "전체 배송 속도"),
        (question + "상담 태도", question + "직원의 상담 태도"),
    ]


LETTERS = "가나다라마바사아자차카타파하거너더러머버서어저처커터퍼허고노"


def worst_names(kind: str, start: int) -> list[str]:
    """이름이 같은 열이 하나도 없어 모두 견줘야 하는 255자 이름 200개."""
    pick = random.Random(start)  # noqa: S311
    numbers = range(start, start + 200)
    return {
        "끝만 다름": lambda: ["가" * 252 + f"{i:03}" for i in numbers],
        "앞만 다름": lambda: [f"{i:03}" + "가" * 252 for i in numbers],
        "두 글자만 되풀이": lambda: ["".join(pick.choices("가나", k=255)) for _ in numbers],
        "글자 순서만 다름": lambda: [
            "".join(pick.sample(LETTERS, 30)) + f"{i:03}" + "가" * 222 for i in numbers
        ],
    }[kind]()


@pytest.mark.parametrize("mode", CompareMode)
@pytest.mark.parametrize("kind", ["끝만 다름", "앞만 다름", "두 글자만 되풀이", "글자 순서만 다름"])
def test_긴_이름_200개의_추천이_1초_안에_끝난다(kind: str, mode: CompareMode) -> None:
    left, right = (names_table(worst_names(kind, start)) for start in (0, 200))
    template = max((t for t in all_templates() if t.mode is mode), key=lambda t: len(t.values))

    started = time.perf_counter()
    suggest_settings(left, right, mode, template)

    assert time.perf_counter() - started < 1
