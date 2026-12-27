# Образ dev-сервісу vitryny для Cloud Run (картка 14). Збирає Cloud Build з `gcloud run deploy --source` (deploy/003-dev-service.md).
# Лише залежності продукту: ops/ і група dev в образ не йдуть.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.10.12 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONPATH=/app/src

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-default-groups --no-install-project

COPY src/ ./src/

# Без журналу запитів uvicorn: він друкує рядок запиту, а там чужі рядки (замок 5).
CMD ["/app/.venv/bin/uvicorn", "vitryny.web.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-access-log", "--proxy-headers", "--forwarded-allow-ips", "*"]
