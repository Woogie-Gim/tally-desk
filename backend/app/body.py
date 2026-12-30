from collections.abc import AsyncIterable

from app.readers.limits import MAX_FILE_BYTES, file_too_large


async def read_limited(chunks: AsyncIterable[bytes], declared_size: str | None) -> bytes:
    """크기를 세면서 받다가 제한을 넘는 순간 멈춤. 알려온 크기는 믿지 않고 참고만 함."""
    if declared_size and declared_size.isascii() and declared_size.isdigit():
        if len(declared_size) > 15 or int(declared_size) > MAX_FILE_BYTES:
            raise file_too_large()
    received = bytearray()
    async for chunk in chunks:
        if len(received) + len(chunk) > MAX_FILE_BYTES:
            raise file_too_large()
        received += chunk
    return bytes(received)
