"""Код для Muse (`/connect`; картка 20; Docs/architecture.md, «Запасний шлях для Muse»; слова — Docs/page-words.md,
«Код для Muse», з канви 2026-12-27).

`GET /connect` (`page`) — та сама сторінка входу без параметрів OAuth і без назви програми: заголовок «Code for
Muse», речення `login.sentence` і блок `pages/login.py: actions` (дві кнопки passkey, рядок `login.how` і «One passkey
works for all your apps.»); у полі `flow` — печатка з позначкою `connect` (`auth/passkey.py: connect_seal`),
`data-base` — `/connect`. Рядок запиту сторінка не читає. Сама вона нічого не пише.

Після passkey (`/connect/new` чи `/connect/existing`) — замість переходу сторінка коду (`issued`), 200 з
`Cache-Control: no-store` (`frame.HEADERS`): заголовок «Code for Muse»; сам код видимим моноширинним текстом у `<p
class="code" data-key>` (не в полі вводу; канва: «код без слова»); рядок стану `#status`; кнопка «Copy» (схована,
доки скрипт `static/muse.js` не готовий); «Paste the code into Muse, in the “…” field. This is not your passkey.» —
лише коли відома назва поля (`MUSE_FIELD`); «Once you close or refresh this page…»; «Lost it? Open this address
again…» з адресою `/connect` від `BASE_URL`. Код показано один раз: сервер його не зберігає (у базі — sha256).
Новий код не вимикає старих: кожен — окрема програма «Muse (via code)» на «Your apps», там її й вимикають. Відмова
passkey — та сама сторінка 400 «Sign-in failed» (`pages/login.py: rejected`).
"""

from html import escape
from pathlib import Path

from starlette.responses import HTMLResponse, Response

from vitryny.auth.passkey import Keyed, connect_seal
from vitryny.out.values import Link
from vitryny.pages import frame
from vitryny.pages.login import actions

PATH = "/connect"
# Назва поля, куди Muse просить вставити ключ: звірити в справжній Muse (картка 20, уточнення 2). Поки невідома —
# None, і речення `muse.where` сторінка не показує (не вигадуємо).
MUSE_FIELD: str | None = None
_SCRIPT = (Path(__file__).parent / "static" / "muse.js").read_bytes()


def page() -> HTMLResponse:
    """200: сторінка `/connect` до входу."""
    lines = [
        f"<h1>{frame.word('muse.title')}</h1>",
        f"<p>{frame.word('login.sentence')}</p>",
        *actions(connect_seal(), PATH),
    ]
    return HTMLResponse(frame.document("\n".join(lines) + "\n"), headers=frame.HEADERS)


def issued(keyed: Keyed) -> HTMLResponse:
    """200: сторінка з кодом для Muse — один раз, без кешу."""
    key = escape(keyed.key.value, quote=True)
    lines = [
        f"<h1>{frame.word('muse.title')}</h1>",
        f'<p class="code" id="key" data-key="{key}">{key}</p>',
        '<p id="status" role="status" tabindex="-1"></p>',
        f'<p><button type="button" id="copy" class="secondary" hidden>{frame.word("muse.copy")}</button></p>',
    ]
    if MUSE_FIELD is not None:
        lines.append(f"<p>{frame.word('muse.where', field=MUSE_FIELD)}</p>")
    lines += [
        f"<p>{frame.word('muse.once')}</p>",
        f"<p>{frame.word('muse.lost', address=Link(PATH).url)}</p>",
        f'<p hidden data-state="copied">{frame.word("muse.copied")}</p>',
        f'<p hidden data-state="copy_failed">{frame.word("muse.copy_failed")}</p>',
        '<script src="/static/muse.js"></script>',
    ]
    return HTMLResponse(frame.document("\n".join(lines) + "\n"), headers=frame.HEADERS)


def script() -> Response:
    """`/static/muse.js` сторінки коду."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})
