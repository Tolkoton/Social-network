"""Фабрика сервера — одна для local і Cloud Run.

Помилки сервера — лише записи `out`: 404 і 405 — `absence`, 500 і решта — `fault`, з тим самим статусом.
Шлях, метод і тіло запиту у відповідь і вивід сервера не йдуть.
"""

import logging

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from vitryny.out.encode import json_response
from vitryny.out.errors import ErrorCode, Refusal, refusal_record
from vitryny.web.routes import ROUTES

_log = logging.getLogger("vitryny.web")
_ABSENCE = (404, 405)


def create_app() -> Starlette:
    app = Starlette(
        routes=ROUTES,
        middleware=[Middleware(_FaultGuard)],
        exception_handlers={HTTPException: _http_refusal},
    )
    # Інакше Router переадресовує «/шлях/» на «/шлях» і кладе в Location рядок запиту, який прийшов.
    app.router.redirect_slashes = False
    return app


async def _http_refusal(request: Request, exc: Exception) -> Response:
    status = exc.status_code if isinstance(exc, HTTPException) else 500
    code = ErrorCode.ABSENCE if status in _ABSENCE else ErrorCode.FAULT
    return json_response(refusal_record(Refusal(code)), status)


class _FaultGuard:
    """Непередбачене виключення — 500 `fault`; у вивід сервера йде лише назва типу виключення, без тексту."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def watched(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, watched)
        except Exception as exc:  # noqa: BLE001 — будь-яке виключення стає `fault`
            _log.error("fault: %s", type(exc).__name__)
            if started:
                return
            await json_response(refusal_record(Refusal(ErrorCode.FAULT)), 500)(scope, receive, send)
