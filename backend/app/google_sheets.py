"""링크로 공개된 구글시트를 csv로 내려받음. 사용자가 준 주소로는 직접 접속하지 않음."""

import asyncio
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import httpx2

from app.body import read_limited
from app.errors import UserError
from app.readers import ReadLimits

SHEETS_HOST = "docs.google.com"
_LOGIN_HOST = "accounts.google.com"
# 내보내기 파일은 이 도메인의 하위 주소로 넘어감
_DOWNLOAD_SUFFIX = ".googleusercontent.com"
_DOCUMENT_PATH = re.compile(r"/spreadsheets/(?:u/[0-9]+/)?d/([A-Za-z0-9_-]{20,100})(?:/.*)?")
_GID = re.compile(r"[0-9]{1,20}")
_MAX_REDIRECTS = 5
_TOTAL_TIMEOUT = 30


class GoogleSheetError(UserError):
    pass


def _not_sheet_url() -> GoogleSheetError:
    return GoogleSheetError(
        "not_google_sheet",
        "구글시트 주소가 아닙니다.",
        "브라우저에서 시트를 열고 주소창의 https://docs.google.com/spreadsheets/d/ 로 "
        "시작하는 주소를 붙여 넣어 주세요.",
    )


def _private_sheet() -> GoogleSheetError:
    return GoogleSheetError(
        "private_google_sheet",
        "공개되지 않은 시트라 불러올 수 없습니다.",
        "구글시트의 공유에서 일반 액세스를 링크가 있는 모든 사용자, 뷰어로 바꾼 뒤 "
        "다시 시도해 주세요.",
    )


def _unavailable() -> GoogleSheetError:
    return GoogleSheetError(
        "google_unavailable",
        "구글시트에서 응답을 받지 못했습니다.",
        "잠시 뒤 다시 시도하거나 시트를 xlsx로 내려받아 올려 주세요.",
    )


@dataclass(frozen=True, slots=True)
class SheetLink:
    document_id: str
    gid: str | None

    def export_url(self) -> str:
        gid = f"&gid={self.gid}" if self.gid else ""
        return f"https://{SHEETS_HOST}/spreadsheets/d/{self.document_id}/export?format=csv{gid}"


def parse_link(url: str) -> SheetLink:
    """주소에서 문서 ID와 gid만 뽑음. 나머지는 모두 버림."""
    try:
        parts = urlsplit(url.strip())
        host, port = parts.hostname, parts.port
    except ValueError:
        raise _not_sheet_url() from None
    match = _DOCUMENT_PATH.fullmatch(parts.path)
    if parts.scheme != "https" or host != SHEETS_HOST or port not in (None, 443) or match is None:
        raise _not_sheet_url()
    # gid는 #gid= 또는 ?gid= 로 들어옴. 화면 주소인 # 쪽을 우선
    for part in (parts.fragment, parts.query):
        for gid in parse_qs(part).get("gid", []):
            if _GID.fullmatch(gid):
                return SheetLink(match[1], gid)
    return SheetLink(match[1], None)


def _check_redirect(url: httpx2.URL) -> None:
    if url.scheme == "https" and url.host == _LOGIN_HOST:
        raise _private_sheet()
    allowed = url.host == SHEETS_HOST or url.host.endswith(_DOWNLOAD_SUFFIX)
    if url.scheme != "https" or not allowed or url.port not in (None, 443) or url.userinfo:
        raise GoogleSheetError(
            "redirect_blocked",
            "구글시트가 허용되지 않은 주소로 연결해 중단했습니다.",
            "시트를 xlsx로 내려받아 파일로 올려 주세요.",
        )


async def download_csv(client: httpx2.AsyncClient, link: SheetLink, limits: ReadLimits) -> bytes:
    try:
        async with asyncio.timeout(_TOTAL_TIMEOUT):
            return await _download(client, httpx2.URL(link.export_url()), limits)
    except (httpx2.HTTPError, httpx2.InvalidURL, TimeoutError):
        raise _unavailable() from None


async def _download(client: httpx2.AsyncClient, url: httpx2.URL, limits: ReadLimits) -> bytes:
    for _ in range(_MAX_REDIRECTS + 1):
        # 이동할 주소를 매번 확인하려고 자동 리다이렉트를 끔
        async with client.stream("GET", url, follow_redirects=False) as response:
            if response.is_redirect:
                url = url.join(response.headers["location"])
                _check_redirect(url)
                continue
            _check_response(response)
            return await read_limited(
                response.aiter_bytes(), response.headers.get("content-length"), limits
            )
    raise _unavailable()


def _check_response(response: httpx2.Response) -> None:
    if response.status_code in (401, 403):
        raise _private_sheet()
    if response.status_code in (400, 404, 410):
        raise GoogleSheetError(
            "google_sheet_not_found",
            "구글시트나 시트 탭을 찾을 수 없습니다.",
            "비교할 탭을 연 상태에서 주소를 다시 복사해 주세요.",
        )
    if response.status_code != 200:
        raise _unavailable()
    # 비공개 시트는 로그인 화면(html)을 정상 응답으로 주기도 함
    if not response.headers.get("content-type", "").lower().startswith("text/csv"):
        raise _private_sheet()
