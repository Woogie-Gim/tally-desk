from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def site(tmp_path: Path) -> TestClient:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>TallyDesk</title>", encoding="utf-8")
    (tmp_path / "assets" / "app-1.js").write_text("1", encoding="utf-8")
    return TestClient(create_app(static_dir=str(tmp_path)))


def test_첫_화면과_빌드_파일을_API와_함께_제공한다(site: TestClient) -> None:
    page = site.get("/")
    assert "TallyDesk" in page.text
    assert page.headers["cache-control"] == "no-cache"
    assert "immutable" in site.get("/assets/app-1.js").headers["cache-control"]
    with site:
        assert site.get("/api/health").json()["status"] == "ok"


def test_없는_API_경로는_화면이_아닌_JSON_404로_답한다(site: TestClient) -> None:
    for method, path in (("GET", "/api/unknown"), ("POST", "/api/unknown"), ("GET", "/api/a/b")):
        response = site.request(method, path)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "unknown_path"
    assert site.get("/assets/none.js").status_code == 404
    assert "immutable" not in site.get("/assets/none.js").headers.get("cache-control", "")
    assert site.get("/%2e%2e/pyproject.toml").status_code == 404


def test_화면_폴더가_없으면_시작하지_않는다(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError):
        create_app(static_dir=str(tmp_path / "없음"))
