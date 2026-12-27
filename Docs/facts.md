# Справжні запуски

Рядок: дата — команда — що відповів сервер чи сервіс.

- 2026-12-27 — `uv run vn call GET /.well-known/oauth-protected-resource` (і `/.well-known/oauth-protected-resource/mcp`) — код 200, `application/json`, `{"resource":"http://localhost:8765/mcp","authorization_servers":["http://localhost:8765"],"bearer_methods_supported":["header"]}`.
- 2026-12-27 — `uv run vn call GET /zq7mark --find zq7mark` — код 404, `{"error":{"code":"absence","field":null}}`, zq7mark: немає (і з фоновим сервером, і з `vn serve`; у виводі `vn serve` мітки теж немає).
- 2026-12-27 — `uv run vn call POST /.well-known/oauth-protected-resource --param a=zq7mark --find zq7mark` — код 405, `{"error":{"code":"absence","field":null}}`, zq7mark: немає.
- 2026-12-27 — `uv run mypy` з пробним `encode("zq7mark")` і `encode({"resource": "zq7mark"})` — дві помилки `arg-type`/`dict-item`; пробний файл прибрано.
