"""Документи CIMD програм `vn` і canary: uvicorn у потоці на `http://127.0.0.1:ПОРТ` (вільний порт) на час команди.

Сервер мережі читає документ за адресою `client_id` (`vitryny.auth.cimd`); http на 127.0.0.1 він приймає лише
тоді, коли сам локальний (BASE_URL local). Https-документ справжньої програми — картка 21.
"""

import json
import socket
import threading
import time
from typing import Self

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

HOST = "127.0.0.1"
_START_SECONDS = 10


class Unserved(Exception):
    """Сервер документів не піднявся."""


def document(client_id: str, name: str, redirect: str) -> dict[str, object]:
    """Документ програми без секрету: `client_id`, назва, одна адреса повернення, `none` на token."""
    return {
        "client_id": client_id,
        "client_name": name,
        "redirect_uris": [redirect],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }


class Documents:
    """Документи за шляхами: `put` кладе документ і повертає його адресу; невідомий шлях — 404 без тіла."""

    def __init__(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((HOST, 0))
            port = int(probe.getsockname()[1])
        self.base = f"http://{HOST}:{port}"
        self._documents: dict[str, bytes] = {}
        self.served = 0
        app = Starlette(routes=[Route("/{path:path}", self._serve, methods=["GET"])])
        config = uvicorn.Config(app, host=HOST, port=port, access_log=False, log_level="warning")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def put(self, path: str, body: dict[str, object] | bytes) -> str:
        """Документ (JSON чи сирі байти) на шляху `/path`; повертає адресу."""
        self._documents["/" + path] = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        return self.base + "/" + path

    async def _serve(self, request: Request) -> Response:
        body = self._documents.get(request.url.path)
        if body is None:
            return Response(status_code=404)
        self.served += 1
        return Response(body, media_type="application/json")

    def __enter__(self) -> Self:
        self._thread.start()
        deadline = time.monotonic() + _START_SECONDS
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                raise Unserved("сервер документів не піднявся")
            time.sleep(0.05)
        return self

    def __exit__(self, *_: object) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)
