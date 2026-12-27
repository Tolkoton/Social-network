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
    # RFC 8414: метадані сервера входу; RFC 7591: значення реєстрації й коди відмови (без опису).
    "oauth.response_type.code": "code",
    "oauth.grant_type.authorization_code": "authorization_code",
    "oauth.grant_type.refresh_token": "refresh_token",
    "oauth.pkce.s256": "S256",
    "oauth.auth_method.none": "none",
    "oauth.error.invalid_redirect_uri": "invalid_redirect_uri",
    "oauth.error.invalid_client_metadata": "invalid_client_metadata",
    # RFC 6749, розділ 4.1.2.1, і RFC 8707, розділ 2: коди відмови authorize (без опису).
    "oauth.error.invalid_client": "invalid_client",
    "oauth.error.invalid_request": "invalid_request",
    "oauth.error.unsupported_response_type": "unsupported_response_type",
    "oauth.error.invalid_target": "invalid_target",
    # RFC 6749, розділи 5.1–5.2: відповідь і коди відмови `/token` (без опису); RFC 6750, розділ 3.1: поганий token.
    "oauth.error.invalid_grant": "invalid_grant",
    "oauth.error.unsupported_grant_type": "unsupported_grant_type",
    "oauth.token_type.bearer": "Bearer",
    "oauth.challenge.invalid_token": ' error="invalid_token",',
    # WebAuthn Level 3: назва rp (як `site.title` у pages/words.py), значення параметрів створення passkey.
    "webauthn.rp.name": "Мережа вітрин",
    "webauthn.type.public_key": "public-key",
    "webauthn.required": "required",
    "webauthn.attestation.none": "none",
    # RFC 9110, заголовок Allow для 405.
    "http.method.post": "POST",
    # RFC 6749, розділ 5.1: відповідь `/token` не кешується.
    "http.cache.no_store": "no-store",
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
    "tool.me.name": "me",
    "tool.me.description": "Свій номер вітрини, її вік у днях, рівень репутації і свої картки. Нічого не передає.",
    "tool.vocab.name": "vocab",
    "tool.vocab.description": (
        "Словник: коди й наші назви, щоб добрати коди до слів людини. Передає назву списку в list:"
        " kinds — види карток, terms — строки картки в днях, langs — мови, countries — країни,"
        " groups — групи словника і скільки в кожній кодів, або назву групи з groups."
    ),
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
