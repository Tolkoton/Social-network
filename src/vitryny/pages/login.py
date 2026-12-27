"""Сторінка входу (Docs/flow.md, «Що роблять програми», крок 3; слова — Docs/page-words.md, «Сторінка входу (OAuth)»).

Згори — хто підключається: назва програми (`shown_name`) у заголовку, під ним «Адреса програми» (`shown_host`: для
CIMD — хост адреси документа, для DCR — хост адреси повернення) і «Повертається на», коли хост повернення інший
(MCP 2026-07-28, security considerations: показати хост; CIMD draft-03, 10.6). Хост 127.0.0.1 чи localhost — «цей
пристрій», а внизу замість «Не впізнаєш цю програму?» — попередження, що так може назватися будь-яка програма
пристрою. Далі речення про те, що зможе програма, і `#actions` (схований, доки скрипт не готовий): головна кнопка
«Створити ключ доступу» (`.primary`), «Один ключ — для всіх твоїх програм.», «Уже маєш ключ?» і так само велика
друга кнопка «Увійти з ключем доступу» (`.secondary`). Кнопки «Скопіювати адресу» й «Почати знову», адреса текстом
(`#address`) і рядки станів (`<p hidden data-state>`) сховані; скрипт показує стан у `#status` (`role=status` —
читач екрана його оголошує). Без JavaScript — рядок `noscript`.

Назва — чужий текст (`client_name`): лише тут, очищена й екранована. Інших слів, крім `pages/words.py`, немає.
Параметри запиту — у прихованому полі `flow` (`auth/flow.py: seal`); `data-lifetime` форми — скільки секунд діє
печатка. Кнопки — `static/passkey.js` (без сторонніх бібліотек). Сама сторінка нічого не пише ні в базу, ні в
журнал. Відмова authorize (`refused`) і відмова passkey (`rejected`) — сторінки 400 `pages/frame.py: refusal`.
"""

import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

from starlette.responses import HTMLResponse, Response

from vitryny.auth.authorize import Flow
from vitryny.auth.flow import LIFETIME, seal
from vitryny.out.errors import ErrorCode
from vitryny.out.texts import Fixed
from vitryny.pages import frame

NAME_SHOWN = 40  # знаків назви програми в заголовку
_SCRIPT = (Path(__file__).parent / "static" / "passkey.js").read_bytes()
_LOOPBACK = frozenset({"127.0.0.1", "localhost"})
# Знаки, що прибираються з назви: керівні, форматні (bidi), приватні, сурогати, розділювачі рядків і абзаців.
_DROP_CATEGORIES = frozenset({"Cc", "Cf", "Co", "Cs", "Zl", "Zp"})
# Лапки (назва стоїть у наших «…»), «·» (читач екрана вимовляє), «/», «\», «:» і схожі на них, знаки, схожі на
# крапку: з ними назва вдає адресу чи шлях (CIMD draft-03, 10.6 і 10.10).
_DROP = frozenset(
    "\"'`«»„“”‟‘’‚‛‹›〝〞〟＂＇"
    "/\\:"
    "∕⁄⧸／＼⧵﹨∶꞉：﹕"
    "·•‧∙⋅・･·᛫⸱⸳܁܂․‥…﹒．｡。"
)
_STATES = (
    "cancel_create",
    "cancel_get",
    "absence",
    "again",
    "unsupported",
    "copied",
    "copy_failed",
    "expired",
    "unready",
)


def shown_name(name: str | None) -> str | None:
    """Назва програми для заголовка: без знаків `_DROP_CATEGORIES` і `_DROP`, пробіли — по одному, до 40 знаків.

    Нічого не лишилося — None (заголовок «Програма підключається…»).
    """
    if name is None:
        return None
    kept: list[str] = []
    for ch in name:
        if ch.isspace():
            kept.append(" ")
        elif ch not in _DROP and unicodedata.category(ch) not in _DROP_CATEGORIES:
            kept.append(ch)
    text = " ".join("".join(kept).split())[:NAME_SHOWN].rstrip()
    return text or None


def shown_host(uri: str) -> str | None:
    """Хост адреси для людини: лише ASCII, без порту, шляху й запиту, малими літерами. 127.0.0.1 і localhost — None
    («цей пристрій»). Адреса не розбирається — порожній рядок (адреси сюди доходять уже перевірені `auth`)."""
    try:
        host = urlsplit(uri).hostname or ""
    except ValueError:
        host = ""
    host = host.encode("ascii", "ignore").decode("ascii")
    return None if host in _LOOPBACK else host


def page(flow: Flow) -> HTMLResponse:
    """200: сторінка входу для доброго запиту."""
    name = shown_name(flow.client_name)
    title = frame.word("login.title_nameless") if name is None else frame.word("login.title", name=name)
    redirect_uri = str(flow.redirect_uri.value)
    back = shown_host(redirect_uri)
    program = back if flow.client_host is None else shown_host("https://" + flow.client_host + "/")
    lines = [f"<h1>{title}</h1>", f"<p>{_host('login.address', program)}</p>"]
    if program != back:
        lines.append(f"<p>{_host('login.returns', back)}</p>")
    lines += [
        f"<p>{frame.word('login.sentence')}</p>",
        '<div id="actions" hidden>',
        f'<p><button type="button" id="create" class="primary">{frame.word("login.create")}</button></p>',
        f'<p class="hint">{frame.word("login.one_key")}</p>',
        f"<p>{frame.word('login.existing_ask')}</p>",
        f'<p><button type="button" id="existing" class="secondary">{frame.word("login.existing")}</button></p>',
        "</div>",
        '<p id="status" role="status" tabindex="-1"></p>',
        *(f'<p hidden data-state="{state}">{frame.word("login." + state)}</p>' for state in _STATES),
        f'<p><button type="button" id="copy" class="secondary" hidden>{frame.word("login.copy")}</button></p>',
        '<p id="address" class="address" hidden></p>',
        f'<p><button type="button" id="restart" class="primary" hidden>{frame.word("login.restart")}</button></p>',
        f"<noscript><p>{frame.word('login.noscript')}</p></noscript>",
        f"<p>{frame.word('login.stranger' if back is not None else 'login.stranger_local')}</p>",
        f'<form id="login" method="post" action="/passkey/new" data-lifetime="{LIFETIME}">',
        f'<input type="hidden" name="flow" value="{seal(flow)}">',
        '<input type="hidden" name="ceremony" value="">',
        '<input type="hidden" name="credential" value="">',
        "</form>",
        '<script src="/static/passkey.js"></script>',
    ]
    return HTMLResponse(frame.document("\n".join(lines) + "\n"), headers=frame.HEADERS)


def refused(error: Fixed) -> HTMLResponse:
    """400 без переходу: програму не впізнано (`invalid_client`) чи неправильний запит (решта кодів authorize)."""
    client = error.text == Fixed("oauth.error.invalid_client").text
    return frame.refusal(error.text, "client" if client else "request")


def rejected() -> HTMLResponse:
    """400 `rejection`: печатка застаріла, ключ не прийнято чи невідомий — «Вхід не вдався», нічого не створено."""
    return frame.refusal(ErrorCode.REJECTION.value, "login")


def script() -> Response:
    """`/static/passkey.js` сторінки входу."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _host(key: str, host: str | None) -> str:
    """«Адреса програми» чи «Повертається на» з хостом або «цей пристрій»."""
    return frame.word(key, host=frame.word("login.this_device") if host is None else host)
