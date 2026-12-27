"""Маршрути сервера. Відповідь для agent — `out.encode` (`json_response`, `redirect_response`); сторінка для людини — `pages`."""

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from vitryny.auth import metadata, passkey, token
from vitryny.auth.authorize import check
from vitryny.auth.refusal import Refusal
from vitryny.auth.register import register as register_client
from vitryny.mcp.server import endpoint as mcp_endpoint
from vitryny.out.encode import Value, json_response, redirect_response
from vitryny.out.errors import ErrorCode, refusal_record
from vitryny.out.errors import Refusal as OutRefusal
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, Link, Secret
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


async def token_endpoint(request: Request) -> Response:
    """Обмін коду чи refresh token на пару token, RFC 6749; відповідь і відмова — з `Cache-Control: no-store`."""
    answer = await run_in_threadpool(token.exchange, await request.body())
    return json_response(answer.record, answer.status, {"Cache-Control": Fixed("http.cache.no_store")})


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


async def passkey_options(request: Request) -> Response:
    """Параметри створення passkey для сторінки входу; печатка `flow` не годиться — 400 `rejection`."""
    record = await run_in_threadpool(passkey.options, await request.body())
    if record is None:
        return json_response(refusal_record(OutRefusal(ErrorCode.REJECTION)), 400)
    return json_response(record)


async def passkey_new(request: Request) -> Response:
    """Відповідь телефона: 303 на адресу програми з одноразовим `code` і `state` або сторінка `rejection`."""
    created = await run_in_threadpool(passkey.new, await request.body())
    if created is None:
        return login.rejected()
    query: dict[str, Fixed | Echo | Secret] = {"code": created.code}
    if created.state is not None:
        query["state"] = created.state
    return redirect_response(created.redirect, query, 303)


async def passkey_existing_options(request: Request) -> Response:
    """Параметри входу passkey-ем до наявної вітрини; печатка `flow` не годиться — 400 `rejection`."""
    record = await run_in_threadpool(passkey.existing_options, await request.body())
    if record is None:
        return json_response(refusal_record(OutRefusal(ErrorCode.REJECTION)), 400)
    return json_response(record)


async def passkey_existing(request: Request) -> Response:
    """Підпис passkey: 303 з `code` і `state` для тієї самої вітрини; невідомий — `absence`, поганий — `rejection`."""
    entered = await run_in_threadpool(passkey.existing, await request.body())
    if entered is None:
        return login.rejected()
    if isinstance(entered, passkey.Missing):
        return login.absent()
    query: dict[str, Fixed | Echo | Secret] = {"code": entered.code}
    if entered.state is not None:
        query["state"] = entered.state
    return redirect_response(entered.redirect, query, 303)


async def passkey_script(request: Request) -> Response:
    return login.script()


ROUTES: list[BaseRoute] = [
    # Усі методи йдуть в обробник: GET і решта — 405 `absence` з рядком у виводі сервера.
    Route("/mcp", mcp_endpoint, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]),
    Route("/.well-known/oauth-protected-resource", protected_resource, methods=["GET"]),
    Route("/.well-known/oauth-protected-resource/mcp", protected_resource, methods=["GET"]),
    Route("/.well-known/oauth-authorization-server", authorization_server, methods=["GET"]),
    Route("/register", register, methods=["POST"]),
    Route("/authorize", authorize, methods=["GET"]),
    Route("/token", token_endpoint, methods=["POST"]),
    Route("/passkey/new/options", passkey_options, methods=["POST"]),
    Route("/passkey/new", passkey_new, methods=["POST"]),
    Route("/passkey/existing/options", passkey_existing_options, methods=["POST"]),
    Route("/passkey/existing", passkey_existing, methods=["POST"]),
    Route("/static/passkey.js", passkey_script, methods=["GET"]),
]
