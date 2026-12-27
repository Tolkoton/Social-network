"""Маршрути сервера. Відповідь для agent — `out.encode` (`json_response`, `redirect_response`); сторінка для людини — `pages`."""

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from vitryny.auth import metadata
from vitryny.auth.authorize import Refusal, check
from vitryny.auth.register import register as register_client
from vitryny.mcp.server import endpoint as mcp_endpoint
from vitryny.out.encode import Value, json_response, redirect_response
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, Link
from vitryny.pages import login


async def protected_resource(request: Request) -> Response:
    """Метадані захищеного ресурсу, RFC 9728."""
    record: Value = {
        "resource": Link("/mcp"),
        "authorization_servers": (Link(""),),
        "bearer_methods_supported": (Fixed("oauth.bearer_method.header"),),
    }
    return json_response(record)


async def authorization_server(request: Request) -> Response:
    """Метадані сервера входу, RFC 8414."""
    return json_response(metadata.record())


async def register(request: Request) -> Response:
    """Реєстрація програми agent, RFC 7591; база — у потоці, щоб не тримати цикл подій."""
    answer = await run_in_threadpool(register_client, await request.body())
    return json_response(answer.record, answer.status)


async def authorize(request: Request) -> Response:
    """Вхід програми agent, RFC 6749: сторінка входу, сторінка з кодом або 302 з `error` на адресу програми."""
    result = await run_in_threadpool(check, request.query_params.multi_items())
    if not isinstance(result, Refusal):
        return login.page(result)
    if result.redirect is None:
        return login.refused(result.error)
    query: dict[str, Fixed | Echo] = {"error": result.error}
    if result.state is not None:
        query["state"] = result.state
    return redirect_response(result.redirect, query)


ROUTES: list[BaseRoute] = [
    # Усі методи йдуть в обробник: GET і решта — 405 `absence` з рядком у виводі сервера.
    Route("/mcp", mcp_endpoint, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]),
    Route("/.well-known/oauth-protected-resource", protected_resource, methods=["GET"]),
    Route("/.well-known/oauth-protected-resource/mcp", protected_resource, methods=["GET"]),
    Route("/.well-known/oauth-authorization-server", authorization_server, methods=["GET"]),
    Route("/register", register, methods=["POST"]),
    Route("/authorize", authorize, methods=["GET"]),
]
