"""Small ASGI gzip middleware for text responses.

Hypercorn doesn't compress responses, and we don't want to gzip images,
audio, PDFs, WASM, or range responses. This only compresses complete,
buffered text responses above a minimum size.
"""

import gzip
from typing import Any, Awaitable, Callable

Scope = dict[str, Any]
Message = dict[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

COMPRESSIBLE_TYPES = (
    "text/",
    "application/javascript",
    "application/json",
    "application/xml",
    "application/xhtml+xml",
    "image/svg+xml",
)


class GZipMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        minimum_size: int = 500,
        compresslevel: int = 6,
    ) -> None:
        self.app = app
        self.minimum_size = minimum_size
        self.compresslevel = compresslevel

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") == "HEAD":
            await self.app(scope, receive, send)
            return

        request_headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        if "gzip" not in request_headers.get("accept-encoding", "").lower():
            await self.app(scope, receive, send)
            return

        start_message: Message | None = None
        candidate = False
        body = bytearray()

        async def send_wrapper(message: Message) -> None:
            nonlocal start_message, candidate

            if message["type"] == "http.response.start":
                start_message = message
                response_headers = {
                    key.decode("latin-1").lower(): value.decode("latin-1")
                    for key, value in message.get("headers", [])
                }
                content_type = (
                    response_headers.get("content-type", "")
                    .split(";")[0]
                    .strip()
                    .lower()
                )
                try:
                    content_length = int(response_headers.get("content-length", "0"))
                except ValueError:
                    content_length = 0

                candidate = (
                    message.get("status") == 200
                    and content_type.startswith(COMPRESSIBLE_TYPES)
                    and "content-encoding" not in response_headers
                    and "content-range" not in response_headers
                    and content_length >= self.minimum_size
                )
                if not candidate:
                    await send(message)
                return

            if message["type"] == "http.response.body":
                if not candidate:
                    await send(message)
                    return

                body.extend(message.get("body", b""))
                if message.get("more_body", False):
                    return

                assert start_message is not None
                if len(body) < self.minimum_size:
                    await send(start_message)
                    await send(
                        {
                            "type": "http.response.body",
                            "body": bytes(body),
                            "more_body": False,
                        }
                    )
                    return

                compressed = gzip.compress(bytes(body), compresslevel=self.compresslevel)
                headers = [
                    (key, value)
                    for key, value in start_message.get("headers", [])
                    if key.decode("latin-1").lower()
                    not in ("content-length", "content-encoding")
                ]
                headers.append((b"content-encoding", b"gzip"))
                headers.append((b"content-length", str(len(compressed)).encode()))
                if not any(
                    key.decode("latin-1").lower() == "vary" for key, _ in headers
                ):
                    headers.append((b"vary", b"Accept-Encoding"))
                start_message["headers"] = headers
                await send(start_message)
                await send(
                    {
                        "type": "http.response.body",
                        "body": compressed,
                        "more_body": False,
                    }
                )
                return

            await send(message)

        await self.app(scope, receive, send_wrapper)
