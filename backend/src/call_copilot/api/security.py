"""Stops other websites from using this backend through your browser.

The problem: while this backend runs, any website open in the same browser can try to call it. The
browser hides most replies from that website, but the request itself still arrives, so it could end
a call. For live connections (WebSockets) the browser doesn't even hide the replies.

How this helps: browsers attach an "Origin" header saying which website a request came from, and a
website cannot fake it. We refuse every origin that isn't our own frontend.

This does not replace the login. A program outside the browser can send any header it likes. It
protects people who *are* signed in, because their browser would send the cookie along.
"""

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class OriginGuard:
    """Runs before every request, both ordinary ones and live connections."""

    def __init__(self, app: ASGIApp, allowed_origins: list[str]) -> None:
        self._app = app
        self._allowed = set(allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            origin = Headers(scope=scope).get("origin")
            # No origin means no other website is involved: a test, or a health check.
            if origin is not None and origin not in self._allowed:
                await self._refuse(scope, receive, send)
                return
        await self._app(scope, receive, send)

    @staticmethod
    async def _refuse(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            await receive()  # the browser's request to connect must be read before it is refused
            await send({"type": "websocket.close", "code": 1008})  # 1008 means "not allowed"
        else:
            response = JSONResponse({"detail": "This website is not allowed."}, status_code=403)
            await response(scope, receive, send)
