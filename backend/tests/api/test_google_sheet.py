from collections.abc import Callable, Iterator
from contextlib import contextmanager

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.google_sheets import GoogleSheetError, parse_link
from app.main import create_app
from app.store import MemoryStore

DOC = "1AbCdEfGhIjKlMnOpQrStUvWxYz_-0123456789"
LINK = f"https://docs.google.com/spreadsheets/d/{DOC}/edit?usp=sharing#gid=42"
EXPORT = f"https://docs.google.com/spreadsheets/d/{DOC}/export?format=csv&gid=42"
CSV = {"content-type": "text/csv"}


@contextmanager
def google(handler: Callable[[httpx2.Request], httpx2.Response]) -> Iterator[tuple]:
    """실제 네트워크 대신 모의 응답을 쓰고 요청한 주소를 기록."""
    requested: list[str] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        requested.append(str(request.url))
        return handler(request)

    app = create_app(MemoryStore(10**8), httpx2.MockTransport(record))
    with TestClient(app) as client:
        yield client, requested


def load(client: TestClient, url: str = LINK) -> httpx2.Response:
    return client.post("/api/sources/google-sheet", json={"url": url})


def test_공개_시트를_새로_조립한_주소로_불러온다() -> None:
    download = "https://doc-0s-sheets.googleusercontent.com/export/file"

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "docs.google.com":
            return httpx2.Response(307, headers={"location": download})
        return httpx2.Response(200, headers=CSV, content="사번,이름\n00123,김하늘\n".encode())

    with google(handler) as (client, requested):
        response = load(client)

    assert response.status_code == 200
    assert response.json()["origin"] == "google_sheet"
    assert response.json()["preview"]["rows"][1]["values"] == ["00123", "김하늘"]
    assert requested == [EXPORT, download]


@pytest.mark.parametrize(
    ("url", "gid"),
    [
        (LINK, "42"),
        (f"https://docs.google.com/spreadsheets/d/{DOC}/edit?gid=7", "7"),
        (f"https://docs.google.com/spreadsheets/u/1/d/{DOC}/edit?gid=7#gid=8", "8"),
        (f"https://docs.google.com/spreadsheets/d/{DOC}", None),
        (f"https://docs.google.com/spreadsheets/d/{DOC}/edit#gid=1%26format%3Dpdf", None),
    ],
)
def test_주소에서_문서_ID와_gid만_뽑는다(url: str, gid: str | None) -> None:
    link = parse_link(url)

    assert (link.document_id, link.gid) == (DOC, gid)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "사번",
        "https://example.com/spreadsheets/d/" + DOC,
        f"http://docs.google.com/spreadsheets/d/{DOC}/edit",
        f"https://docs.google.com.evil.com/spreadsheets/d/{DOC}/edit",
        f"https://docs.google.com@evil.com/spreadsheets/d/{DOC}/edit",
        f"https://evil.com/?u=https://docs.google.com/spreadsheets/d/{DOC}",
        f"https://docs.google.com:8443/spreadsheets/d/{DOC}/edit",
        "https://docs.google.com/document/d/" + DOC,
        "https://docs.google.com/spreadsheets/d/../../evil",
        "https://docs.google.com/spreadsheets/d/e/2PACX-1vT/pubhtml",
        "http://127.0.0.1:8000/",
        "https://[broken",
    ],
)
def test_구글시트가_아닌_주소는_접속하지_않고_거부한다(url: str) -> None:
    with pytest.raises(GoogleSheetError) as error:
        parse_link(url)
    assert error.value.code == "not_google_sheet"

    with google(lambda _: httpx2.Response(200, headers=CSV)) as (client, requested):
        assert load(client, url).status_code == 422
    assert requested == []


@pytest.mark.parametrize(
    "location",
    [
        "https://evil.com/file",
        "http://docs.google.com/file",
        "http://169.254.169.254/latest/meta-data",
        "https://evilgoogleusercontent.com/file",
        "https://googleusercontent.com.evil.com/file",
        "https://user@docs.google.com/file",
        "https://docs.google.com:8443/file",
        "//evil.com/file",
    ],
)
def test_구글_밖으로의_리다이렉트는_따라가지_않는다(location: str) -> None:
    with google(lambda _: httpx2.Response(302, headers={"location": location})) as (
        client,
        requested,
    ):
        response = load(client)

    assert (response.status_code, response.json()["error"]["code"]) == (502, "redirect_blocked")
    assert requested == [EXPORT]


@pytest.mark.parametrize(
    "answer",
    [
        httpx2.Response(302, headers={"location": "https://accounts.google.com/ServiceLogin"}),
        httpx2.Response(401),
        httpx2.Response(403),
        httpx2.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text="로그인"),
    ],
)
def test_비공개_시트는_공유_설정을_안내한다(answer: httpx2.Response) -> None:
    with google(lambda _: answer) as (client, requested):
        response = load(client)

    error = response.json()["error"]
    assert (response.status_code, error["code"]) == (422, "private_google_sheet")
    assert "링크가 있는 모든 사용자" in error["solution"]
    assert requested == [EXPORT]


def test_없는_시트와_구글_장애를_구분한다() -> None:
    def fail(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("연결 실패")

    for handler, code in (
        (lambda _: httpx2.Response(404), "google_sheet_not_found"),
        (lambda _: httpx2.Response(500), "google_unavailable"),
        (fail, "google_unavailable"),
    ):
        with google(handler) as (client, _):
            assert load(client).json()["error"]["code"] == code


def test_리다이렉트가_끝나지_않으면_중단한다() -> None:
    with google(lambda _: httpx2.Response(302, headers={"location": EXPORT})) as (client, seen):
        assert load(client).json()["error"]["code"] == "google_unavailable"
    assert len(seen) == 6


def test_10MB가_넘는_시트는_받는_도중_멈춘다() -> None:
    sent = 0

    async def chunks():
        nonlocal sent
        for _ in range(100):
            sent += 1
            yield b"a" * 1024 * 1024

    with google(lambda _: httpx2.Response(200, headers=CSV, content=chunks())) as (client, _):
        assert load(client).status_code == 413
    assert sent == 11
