import threading

import anyio
import pytest

from app.worker import HeavyWorker, ServerBusyError


async def _until(condition) -> None:
    with anyio.fail_after(5):
        while not condition():
            await anyio.sleep(0.005)


def test_기다리는_요청이_가득_차면_거절하고_끝나면_다시_받는다() -> None:
    async def main() -> None:
        worker, release, done = HeavyWorker(1, max_waiting=1), threading.Event(), []

        async def job(name: str) -> None:
            await worker.run(release.wait, 5)
            done.append(name)

        async with anyio.create_task_group() as group:
            group.start_soon(job, "첫째")
            await _until(lambda: worker._slots.available_tokens == 0)
            group.start_soon(job, "둘째")
            await _until(lambda: worker._slots.statistics().tasks_waiting == 1)
            with pytest.raises(ServerBusyError):
                await worker.run(int)
            # 결과 표 조회는 긴 작업과 관계없이 응답
            assert await worker.run_light(int) == 0
            release.set()
        assert done == ["첫째", "둘째"]
        assert await worker.run(int) == 0

    anyio.run(main)


def test_오래_기다리면_거절하고_하던_작업은_계속한다() -> None:
    async def main() -> None:
        worker, release = HeavyWorker(1, max_waiting=5, max_wait=0.05), threading.Event()
        async with anyio.create_task_group() as group:
            group.start_soon(worker.run, release.wait, 5)
            await _until(lambda: worker._slots.available_tokens == 0)
            with pytest.raises(ServerBusyError):
                await worker.run(int)
            assert worker._slots.available_tokens == 0
            release.set()
        assert await worker.run(int) == 0

    anyio.run(main)


def test_작업이_실패해도_자리를_돌려준다() -> None:
    async def main() -> None:
        worker = HeavyWorker(1, max_waiting=1)
        for _ in range(3):
            with pytest.raises(ValueError):
                await worker.run(int, "가")

    anyio.run(main)


def test_메모리에_든_파일_수를_작업과_대기_수만큼만_받는다() -> None:
    worker = HeavyWorker(1, max_waiting=1)
    with worker.holding_file(), worker.holding_file():
        with pytest.raises(ServerBusyError), worker.holding_file():
            pass
    with worker.holding_file():
        pass

    unlimited = HeavyWorker(1)
    with unlimited.holding_file(), unlimited.holding_file(), unlimited.holding_file():
        pass
