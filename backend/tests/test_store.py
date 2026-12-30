import pytest
from conftest import FakeClock

from app.store import ExpiredError, MemoryStore, NotFoundError, StoreFullError


def test_30분이_지나면_만료되고_조회해도_연장되지_않는다() -> None:
    clock = FakeClock()
    store = MemoryStore(100, clock=clock)
    key = store.put("값", {1: 10})

    clock.now = 30 * 60 - 1
    assert store.get(key, str) == "값"
    clock.now = 30 * 60
    with pytest.raises(ExpiredError):
        store.get(key, str)
    assert store.used_bytes() == 0


def test_없는_ID와_종류가_다른_ID를_찾을_수_없다고_알린다() -> None:
    store = MemoryStore(100)
    key = store.put("값", {})

    with pytest.raises(NotFoundError):
        store.get("없는-ID", str)
    with pytest.raises(NotFoundError):
        store.get(key, int)


def test_상한을_넘으면_기존_자료를_지우지_않고_거절한다() -> None:
    store = MemoryStore(100)
    first = store.put("1", {1: 60})

    with pytest.raises(StoreFullError):
        store.put("2", {2: 41})
    assert store.get(first, str) == "1"
    second = store.put("2", {2: 40})
    with pytest.raises(StoreFullError):
        store.resize(second, {2: 41})
    store.delete(first)
    store.resize(second, {2: 100})
    assert store.used_bytes() == 100


def test_함께_쓰는_자료는_한_번만_센다() -> None:
    store = MemoryStore(100)
    first = store.put("파일", {1: 80})
    store.put("결과", {1: 80, 2: 20})

    assert store.used_bytes() == 100
    store.delete(first)
    assert store.used_bytes() == 100


def test_ID는_추측할_수_없게_길고_매번_다르다() -> None:
    store = MemoryStore(100)
    keys = {store.put("", {}) for _ in range(100)}

    # 24바이트 난수
    assert len(keys) == 100
    assert all(len(key) == 32 for key in keys)
