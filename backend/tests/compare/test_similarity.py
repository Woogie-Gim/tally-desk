import random

import pytest

from app.compare.similarity import partner_name_key, similarity


def test_법인_표기와_공백과_기호는_이름_차이로_보지_않는다() -> None:
    assert partner_name_key("㈜ 한빛-상사") == partner_name_key("한빛상사 주식회사") == "한빛상사"


def test_인자_순서와_관계없이_값이_같다() -> None:
    assert similarity("한빛상사", "상사한빛유통") == similarity("상사한빛유통", "한빛상사")


@pytest.mark.parametrize("cutoff", [0.4, 0.7])
def test_cutoff는_기준_이상인_값을_바꾸지_않는다(cutoff: float) -> None:
    rng = random.Random(3)  # noqa: S311
    for _ in range(2000):
        a, b = ("".join(rng.choices("가나다라마", k=rng.randint(1, 6))) for _ in range(2))
        exact = similarity(a, b)
        assert similarity(a, b, cutoff) in ((exact,) if exact >= cutoff else (exact, 0.0))
