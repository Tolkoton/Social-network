"""`/mcp` — streamable HTTP без сесій: лише POST з одним запитом JSON-RPC, відповідь `application/json`.

Без заголовка `Authorization` відповідає лише `tools/call` для tool з `without_token` (`about`); решта — 401 з
`WWW-Authenticate`, де адреса метаданих ресурсу. Із заголовком — `auth/token.py: bearer`: живий access token дає
`Access` (вітрина й програма) і всі методи; поганий token — 401 з `error="invalid_token"` і тією самою адресою.
Номер вітрини tool бере лише з `Access`, не з аргументів.

Ресурси MCP Apps (картка 57, `apps.py`): `initialize` оголошує `resources`; `resources/list` і `resources/read` — як
`tools/list`, лише з token. `resources/read`: `params` не того вигляду (`registry.resource_params`) — `INVALID_PARAMS`,
невідомий `uri` — помилка JSON-RPC -32002 з повідомленням `absence`; `uri`, що прийшов, ніде не повторюється.

На кожен виклик у stdout — один рядок JSON через `encode`: метод і tool із нашого переліку (інакше null),
`program` (`k-` програми з token, інакше null), HTTP-код. Аргументів, `uri` і `id` рядок не має (з цих рядків картка
58 рахує виклики).
"""

import sys
from collections.abc import Mapping

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import Response

from vitryny.auth.token import Access, bearer
from vitryny.mcp import registry, rpc
from vitryny.mcp.rpc import RpcError
from vitryny.out.encode import Value, encode, json_response
from vitryny.out.errors import ErrorCode, Refusal, refusal_record
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, Id, Link, Num

# Версії MCP, які сервер знає; перша — його власна.
_VERSIONS: dict[str, str] = {
    "2026-07-28": "mcp.version.2026_07_28",
    "2025-11-25": "mcp.version.2025_11_25",
    "2025-06-18": "mcp.version.2025_06_18",
}
_LATEST = "mcp.version.2026_07_28"
_METHODS: dict[str, str] = {
    "initialize": "mcp.method.initialize",
    "notifications/initialized": "mcp.method.initialized",
    "tools/list": "mcp.method.tools_list",
    "tools/call": "mcp.method.tools_call",
    "resources/list": "mcp.method.resources_list",
    "resources/read": "mcp.method.resources_read",
}
_CHALLENGE = (
    Fixed("oauth.scheme.bearer"),
    Fixed("oauth.challenge.resource_metadata"),
    Link("/.well-known/oauth-protected-resource/mcp"),
    Fixed("oauth.challenge.close"),
)
_INVALID_TOKEN = (
    Fixed("oauth.scheme.bearer"),
    Fixed("oauth.challenge.invalid_token"),
    Fixed("oauth.challenge.resource_metadata"),
    Link("/.well-known/oauth-protected-resource/mcp"),
    Fixed("oauth.challenge.close"),
)


class _Trace:
    """Що з виклику можна записати: лише наші `Fixed`."""

    method: Fixed | None = None
    tool: Fixed | None = None
    program: Id | None = None


async def endpoint(request: Request) -> Response:
    trace = _Trace()
    try:
        response = await _answer(request, trace)
    except Exception:
        _log(trace, 500)
        raise
    _log(trace, response.status_code)
    return response


async def _answer(request: Request, trace: _Trace) -> Response:
    if request.method != "POST":
        return json_response(refusal_record(Refusal(ErrorCode.ABSENCE)), 405, {"Allow": Fixed("http.method.post")})
    header = request.headers.get("mcp-protocol-version")
    if header is not None and header not in _VERSIONS:
        return json_response(rpc.error(None, RpcError.INVALID_REQUEST), 400)
    call = rpc.parse(await request.body())
    if isinstance(call, rpc.Broken):
        return json_response(rpc.error(call.id, call.error), 400)
    method_key = _METHODS.get(call.method)
    trace.method = None if method_key is None else Fixed(method_key)
    tool = _tool(call) if method_key == "mcp.method.tools_call" else None
    trace.tool = None if tool is None else tool.name
    header = request.headers.get("authorization")
    access: Access | None = None
    if header is not None:
        access = await run_in_threadpool(bearer, header)
        if access is None:
            return json_response(refusal_record(Refusal(ErrorCode.TOKEN)), 401, {"WWW-Authenticate": _INVALID_TOKEN})
        trace.program = access.client
    elif tool is None or not tool.without_token:
        return json_response(refusal_record(Refusal(ErrorCode.TOKEN)), 401, {"WWW-Authenticate": _CHALLENGE})
    if call.id is None:
        # Повідомлення: JSON-RPC не відповідає на нього тілом.
        return Response(status_code=202)
    return json_response(await run_in_threadpool(_dispatch, call.id, method_key, call.params, tool, access))


def _dispatch(
    request_id: Echo,
    method_key: str | None,
    params: Mapping[str, object],
    tool: registry.Tool | None,
    access: Access | None,
) -> Value:
    if method_key == "mcp.method.initialize":
        return rpc.result(request_id, _initialize(params))
    if method_key == "mcp.method.tools_list":
        return rpc.result(request_id, registry.list_record())
    if method_key == "mcp.method.tools_call":
        arguments = params.get("arguments", {})
        if tool is None or not isinstance(arguments, dict):
            return rpc.error(request_id, RpcError.INVALID_PARAMS)
        return rpc.result(request_id, registry.call(tool, access, arguments))
    if method_key == "mcp.method.resources_list":
        return rpc.result(request_id, registry.resources_record())
    if method_key == "mcp.method.resources_read":
        if not registry.resource_params(params):
            return rpc.error(request_id, RpcError.INVALID_PARAMS)
        read = registry.resource_read(params)
        if read is None:
            return rpc.error(request_id, RpcError.RESOURCE_ABSENT)
        return rpc.result(request_id, read)
    return rpc.error(request_id, RpcError.METHOD_NOT_FOUND)


def _initialize(params: Mapping[str, object]) -> Value:
    """`protocolVersion` — версія клієнта, якщо сервер її знає, інакше власна. `instructions` — з чого почати
    (картка 26): Майстерня, `topics`, `subscribe`, як людині зручніше, і щоденний візит рядком розкладу."""
    asked = params.get("protocolVersion")
    version = _VERSIONS.get(asked, _LATEST) if isinstance(asked, str) else _LATEST
    return {
        "protocolVersion": Fixed(version),
        "capabilities": {"tools": {}, "resources": {}},
        "serverInfo": {
            "name": Fixed("mcp.server.name"),
            "title": Fixed("mcp.server.title"),
            "version": Fixed("version"),
        },
        "instructions": Fixed("mcp.instructions"),
    }


def _tool(call: rpc.Call) -> registry.Tool | None:
    name = call.params.get("name")
    return registry.TOOLS.get(name) if isinstance(name, str) else None


def _log(trace: _Trace, status: int) -> None:
    line: Value = {
        "method": trace.method,
        "tool": trace.tool,
        "program": trace.program,
        "status": Num(status, 100, 599),
    }
    sys.stdout.buffer.write(encode(line) + b"\n")
    sys.stdout.flush()
