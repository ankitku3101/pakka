import urllib.request

TIMEOUT_S = 10


def http(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> bytes:
    request = urllib.request.Request(
        url, data=body, method=method, headers=headers or {}
    )
    request.add_header("User-Agent", "pakka")  # some APIs block urllib's default agent
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        body_bytes: bytes = response.read()
        return body_bytes
