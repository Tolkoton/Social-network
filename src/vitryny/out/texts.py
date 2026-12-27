"""Сталі тексти сервера й сталі значення протоколів — лише тут, за ключем."""

from dataclasses import dataclass

TEXTS: dict[str, str] = {
    # RFC 9728, bearer_methods_supported; RFC 6750, схема заголовка Authorization.
    "oauth.bearer_method.header": "header",
    "oauth.scheme.bearer": "Bearer",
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
