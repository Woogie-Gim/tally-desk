import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from app.version import APP_VERSION


def test_상태_확인은_정상과_버전을_반환한다(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": APP_VERSION}


def test_없는_API_경로는_404를_반환한다(client: TestClient) -> None:
    assert client.get("/api/unknown").status_code == 404


def test_앱_버전은_pyproject와_같다() -> None:
    pyproject = Path(__file__).parents[1] / "pyproject.toml"
    project = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]

    assert project["version"] == APP_VERSION
