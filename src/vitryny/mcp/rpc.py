"""JSON-RPC 2.0 для MCP: одне тіло — один запит чи повідомлення, без пакетів.

Власний мінімальний обробник, не SDK `mcp` (Docs/conventions.md, «MCP»). У відповідь іде лише `out`: `id` — `Echo`,
коди й повідомлення помилок — сталі, без назви методу чи параметра. Метод і `params` лишаються всередині сервера.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, EchoRefused, Num

_CODE_LO, _CODE_HI = -32768, -32000


class RpcError(Enum):
    """Помилки JSON-RPC 2.0, розділ 5.1 (і -32002 MCP): код і ключ сталого повідомлення."""

    PARSE = (-32700, "jsonrpc.error.parse")
    INVALID_REQUEST = (-32600, "jsonrpc.error.invalid_request")
    METHOD_NOT_FOUND = (-32601, "jsonrpc.error.method_not_found")
    INVALID_PARAMS = (-32602, "jsonrpc.error.invalid_params")
    # MCP, resources/read: ресурсу немає (-32002); повідомлення — наш код `absence` (картка 57).
    RESOURCE_ABSENT = (-32002, "mcp.error.absence")


@dataclass(frozen=True)
class Call:
    """Розібраний запит. `id` — None, коли це повідомлення. `method` і `params` у вихід не йдуть."""

    id: Echo | None
    method: str
    params: Mapping[str, object]


@dataclass(frozen=True)
class Broken:
    """Тіло, яке не є одним запитом JSON-RPC. `id` — лише якщо його вдалося взяти як `Echo`."""

    error: RpcError
    id: Echo | None = None


def parse(body: bytes) -> Call | Broken:
    try:
        message = json.loads(body, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        return Broken(RpcError.PARSE)
    if not isinstance(message, dict):
        return Broken(RpcError.INVALID_REQUEST)
    request_id: Echo | None = None
    if "id" in message:
        try:
            request_id = Echo(message["id"])
        except EchoRefused:
            return Broken(RpcError.INVALID_REQUEST)
    if message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return Broken(RpcError.INVALID_REQUEST, request_id)
    params = message.get("params", {})
    if not isinstance(params, dict):
        return Broken(RpcError.INVALID_PARAMS, request_id)
    return Call(request_id, message["method"], params)


def result(request_id: Echo, record: Value) -> Value:
    return {"jsonrpc": Fixed("jsonrpc.version"), "id": request_id, "result": record}


def error(request_id: Echo | None, kind: RpcError) -> Value:
    code, key = kind.value
    return {
        "jsonrpc": Fixed("jsonrpc.version"),
        "id": request_id,
        "error": {"code": Num(code, _CODE_LO, _CODE_HI), "message": Fixed(key)},
    }


def _no_constant(_: str) -> object:
    # NaN та Infinity — не JSON (RFC 8259); json.loads без цього їх приймає.
    raise ValueError("не JSON")
