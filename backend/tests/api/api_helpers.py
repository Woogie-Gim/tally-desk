from urllib.parse import quote

from httpx2 import Response


def upload(client, filename: str, data) -> Response:
    return client.post("/api/sources/file", content=data, headers={"X-Filename": quote(filename)})
