"""파일 읽기와 비교처럼 오래 걸리는 일을 이벤트 루프 밖에서 실행."""

from collections.abc import Callable

from anyio import CapacityLimiter, to_thread

# 동시에 많이 돌려도 빨라지지 않고 메모리만 늘어 둘로 제한
MAX_HEAVY_JOBS = 2


class HeavyWorker:
    def __init__(self) -> None:
        self._limiter = CapacityLimiter(MAX_HEAVY_JOBS)

    async def run[T](self, function: Callable[..., T], *args: object) -> T:
        return await to_thread.run_sync(function, *args, limiter=self._limiter)
