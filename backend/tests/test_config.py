from pathlib import Path

import pytest

from app.config import ENV_NAMES, ServerLimits, load_limits

DEPLOY_ENV = Path(__file__).parents[2] / "deploy" / "render.env"


def test_환경변수가_없으면_로컬_기본값을_쓴다() -> None:
    assert load_limits({}) == ServerLimits(300, 10, 200, 50_000, 1_500_000, 2, None, None)
    assert load_limits({"TALLYDESK_MAX_ROWS": " "}).rows == 50_000


def test_환경변수마다_해당하는_제한을_바꾼다() -> None:
    environ = {name: str(number) for number, name in enumerate(ENV_NAMES.values(), start=1)}

    assert load_limits(environ) == ServerLimits(*range(1, 9))


@pytest.mark.parametrize("value", ["0", "-1", "1.5", "많이"])
def test_잘못된_값이면_이름을_알리고_시작하지_않는다(value: str) -> None:
    with pytest.raises(ValueError, match="TALLYDESK_STORE_MB"):
        load_limits({"TALLYDESK_STORE_MB": value})


def test_배포_값_파일은_모든_제한을_정하고_로컬보다_크지_않다() -> None:
    lines = DEPLOY_ENV.read_text(encoding="utf-8").splitlines()
    environ = dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))

    assert set(environ) == set(ENV_NAMES.values())
    deployed, local = load_limits(environ), ServerLimits()
    for name in ("store_mb", "file_mb", "uncompressed_mb", "rows", "export_cells", "heavy_jobs"):
        assert getattr(deployed, name) <= getattr(local, name)
