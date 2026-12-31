from collections.abc import AsyncIterable

from app.readers.limits import DEFAULT_LIMITS, ReadLimits, file_too_large


def declares_more_than(declared_size: str | None, max_bytes: int) -> bool:
    """Content-Length만 보고 미리 거절할 수 있는지 여부. 없거나 숫자가 아니면 판단하지 않음."""
    if not (declared_size and declared_size.isascii() and declared_size.isdigit()):
        return False
    return len(declared_size) > 15 or int(declared_size) > max_bytes


async def read_limited(
    chunks: AsyncIterable[bytes], declared_size: str | None, limits: ReadLimits = DEFAULT_LIMITS
) -> bytes:
    """크기를 세면서 받다가 제한을 넘는 순간 멈춤. 알려온 크기는 믿지 않고 참고만 함."""
    if declares_more_than(declared_size, limits.file_bytes):
        raise file_too_large(limits)
    received = bytearray()
    async for chunk in chunks:
        if len(received) + len(chunk) > limits.file_bytes:
            raise file_too_large(limits)
        received += chunk
    return bytes(received)
