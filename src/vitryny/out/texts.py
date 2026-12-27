"""Сталі тексти сервера й сталі значення протоколів — лише тут, за ключем."""

from dataclasses import dataclass

from vitryny import __version__

TEXTS: dict[str, str] = {
    # Версія сервера: `about` і `serverInfo` у MCP.
    "version": __version__,
    # RFC 9728, bearer_methods_supported; RFC 6750, схема заголовка Authorization.
    "oauth.bearer_method.header": "header",
    "oauth.scheme.bearer": "Bearer",
    # RFC 9728, розділ 5.1: WWW-Authenticate: Bearer resource_metadata="АДРЕСА".
    "oauth.challenge.resource_metadata": ' resource_metadata="',
    "oauth.challenge.close": '"',
    # RFC 9110, заголовок Allow для 405.
    "http.method.post": "POST",
    # JSON-RPC 2.0: версія і повідомлення помилок (розділ 5.1).
    "jsonrpc.version": "2.0",
    "jsonrpc.error.parse": "Parse error",
    "jsonrpc.error.invalid_request": "Invalid Request",
    "jsonrpc.error.method_not_found": "Method not found",
    "jsonrpc.error.invalid_params": "Invalid params",
    # MCP: версії протоколу, методи, ім'я сервера, тип блоку вмісту.
    "mcp.version.2026_07_28": "2026-07-28",
    "mcp.version.2025_11_25": "2025-11-25",
    "mcp.version.2025_06_18": "2025-06-18",
    "mcp.method.initialize": "initialize",
    "mcp.method.initialized": "notifications/initialized",
    "mcp.method.tools_list": "tools/list",
    "mcp.method.tools_call": "tools/call",
    "mcp.server.name": "vitryny",
    "mcp.content.text": "text",
    # JSON Schema: типи в inputSchema.
    "schema.type.object": "object",
    "schema.type.integer": "integer",
    "schema.type.string": "string",
    # Tools: назва й опис за Docs/architecture.md, «Tools для agents».
    "tool.about.name": "about",
    "tool.about.description": "Версії сервера й словника. Нічого не передає, працює без token.",
}


@dataclass(frozen=True)
class Fixed:
    """Сталий текст із `TEXTS`. Невідомий ключ — LookupError (ключ — наш код, але й його не друкуємо)."""

    key: str

    def __post_init__(self) -> None:
        if self.key not in TEXTS:
            raise LookupError("Fixed: ключа немає в TEXTS")

    @property
    def text(self) -> str:
        return TEXTS[self.key]
