"""파일 읽기와 비교처럼 오래 걸리는 일을 이벤트 루프 밖에서 실행."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from anyio import CapacityLimiter, fail_after, to_thread

from app.errors import UserError

# 결과 표를 넘겨 보는 가벼운 조회. 다른 사람의 긴 작업을 기다리지 않게 따로 둠
_LIGHT_JOBS = 2


class ServerBusyError(UserError):
    def __init__(self) -> None:
        super().__init__(
            "server_busy",
            "다른 작업을 처리하고 있어 지금은 요청을 받을 수 없습니다.",
            "1분쯤 뒤 다시 시도해 주세요. 올려 둔 자료와 결과는 보관 시간 동안 그대로 있습니다.",
        )


class HeavyWorker:
    """동시에 많이 돌려도 빨라지지 않고 메모리만 늘어 수를 제한."""

    def __init__(
        self, jobs: int = 2, max_waiting: int | None = None, max_wait: float | None = None
    ) -> None:
        self._slots = CapacityLimiter(jobs)
        self._threads = CapacityLimiter(jobs)
        self._light = CapacityLimiter(_LIGHT_JOBS)
        self._max_waiting = max_waiting
        self._max_wait = max_wait
        self._max_files = None if max_waiting is None else jobs + max_waiting
        self._files = 0

    async def run[T](self, function: Callable[..., T], *args: object) -> T:
        """차례를 기다려 실행. 기다리는 요청이 많거나 오래 기다리면 거절."""
        waiting = self._slots.statistics().tasks_waiting
        if self._max_waiting is not None and self._slots.available_tokens < 1:
            if waiting >= self._max_waiting:
                raise ServerBusyError
        try:
            with fail_after(self._max_wait):
                await self._slots.acquire()
        except TimeoutError:
            raise ServerBusyError from None
        try:
            return await to_thread.run_sync(function, *args, limiter=self._threads)
        finally:
            self._slots.release()

    async def run_light[T](self, function: Callable[..., T], *args: object) -> T:
        return await to_thread.run_sync(function, *args, limiter=self._light)

    @contextmanager
    def holding_file(self) -> Iterator[None]:
        """받는 중이거나 차례를 기다리는 파일이 메모리에 쌓이지 않게 수를 셈."""
        if self._max_files is not None and self._files >= self._max_files:
            raise ServerBusyError
        self._files += 1
        try:
            yield
        finally:
            self._files -= 1
