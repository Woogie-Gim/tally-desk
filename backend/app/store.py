"""읽은 데이터와 결과를 메모리에만 잠시 보관."""

import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.errors import UserError

TTL_SECONDS = 30 * 60
# 만료와 없음을 구분해 안내하려고 기억하는 ID 수. 내용은 남기지 않음
_MAX_EXPIRED_IDS = 10_000

# 보관 중인 객체의 id()와 추정 바이트. 데이터와 결과가 같은 시트를 함께 쓰면 한 번만 셈
type Parts = Mapping[int, int]


class StoreFullError(UserError):
    def __init__(self) -> None:
        super().__init__(
            "store_full",
            "서버가 잠시 보관할 수 있는 양을 넘었습니다.",
            "처음부터 다시 시작을 눌러 이전 자료를 지우거나, 잠시 뒤 다시 시도해 주세요.",
        )


class NotFoundError(UserError):
    def __init__(self) -> None:
        super().__init__("not_found", "요청한 자료를 찾을 수 없습니다.", "파일을 다시 올려 주세요.")


class ExpiredError(UserError):
    def __init__(self) -> None:
        super().__init__(
            "expired", "보관 시간 30분이 지나 자료를 삭제했습니다.", "파일을 다시 올려 주세요."
        )


@dataclass(slots=True)
class _Entry:
    value: object
    parts: Parts
    expires_at: float


class MemoryStore:
    def __init__(
        self,
        max_bytes: int,
        ttl: float = TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_bytes = max_bytes
        self._ttl = ttl
        self._clock = clock
        self._entries: dict[str, _Entry] = {}
        self._expired: OrderedDict[str, None] = OrderedDict()
        self._lock = threading.Lock()

    def put(self, value: object, parts: Parts) -> str:
        """새 ID로 보관. 다른 사용자의 자료를 밀어내지 않고 가득 차면 거절."""
        with self._lock:
            self._purge()
            self._check_capacity(parts, exclude=None)
            key = secrets.token_urlsafe(24)
            self._entries[key] = _Entry(value, parts, self._clock() + self._ttl)
            return key

    def resize(self, key: str, parts: Parts) -> None:
        """시트를 더 읽어 커진 크기를 반영. 보관 시간은 늘리지 않음."""
        with self._lock:
            entry = self._find(key)
            self._check_capacity(parts, exclude=key)
            entry.parts = parts

    def get[T](self, key: str, type_: type[T]) -> T:
        with self._lock:
            value = self._find(key).value
        if not isinstance(value, type_):
            raise NotFoundError
        return value

    def seconds_left(self, key: str) -> int:
        with self._lock:
            return int(self._find(key).expires_at - self._clock())

    def delete(self, key: str) -> None:
        with self._lock:
            self._entries.pop(key, None)

    def purge(self) -> None:
        with self._lock:
            self._purge()

    def used_bytes(self) -> int:
        with self._lock:
            return self._total({}, exclude=None)

    def _find(self, key: str) -> _Entry:
        self._purge()
        if entry := self._entries.get(key):
            return entry
        raise ExpiredError if key in self._expired else NotFoundError

    def _purge(self) -> None:
        now = self._clock()
        for key in [key for key, entry in self._entries.items() if entry.expires_at <= now]:
            del self._entries[key]
            self._expired[key] = None
        while len(self._expired) > _MAX_EXPIRED_IDS:
            self._expired.popitem(last=False)

    def _total(self, parts: Parts, exclude: str | None) -> int:
        unique = dict(parts)
        for key, entry in self._entries.items():
            if key != exclude:
                unique.update(entry.parts)
        return sum(unique.values())

    def _check_capacity(self, parts: Parts, exclude: str | None) -> None:
        if self._total(parts, exclude) > self._max_bytes:
            raise StoreFullError
