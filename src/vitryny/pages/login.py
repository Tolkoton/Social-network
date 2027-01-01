"""Сторінка входу (Docs/flow.md, «Що роблять програми», крок 3; слова — Docs/page-words.md, «Сторінка входу (OAuth)»).

Слова — англійською (картка 10c). Порядок згори (`page`): заголовок з назвою програми (`shown_name`); «App address»
(`shown_host`: для CIMD — хост адреси документа, для DCR — хост адреси повернення) і «Returns to», коли хост
повернення інший (MCP 2026-07-28, security considerations: показати хост; CIMD draft-03, 10.6) — хост жирним
(`<strong>`), 127.0.0.1 чи localhost — «this device»; одразу під адресою — «Don’t recognize this app?…» або для «this
device» попередження «Any app on this device can use this name…» (його читають до кнопок); речення про те, що зможе
програма; рядок стану `#status` (`role=status` — читач екрана його оголошує; `tabindex=-1` — скрипт ставить на нього
фокус після невдачі); сховані «Copy address», адреса текстом (`#address`) і «Start again»; `#actions` (схований, доки
скрипт не готовий): головна кнопка «Create a passkey» (`.primary`), під нею `.hint` — що попросить телефон чи
комп'ютер (пароля не треба) і «One passkey works for all your apps.», далі `.ask` «Already have a passkey?» і так
само велика друга кнопка «Sign in with a passkey» (`.secondary`). Нижче — сховані рядки станів (`<p hidden
data-state>`, серед них «Getting ready…»: скрипт бере текст лише з них), рядок `noscript` і форма. Одразу під
`#actions` (видно й без скрипта) — `login.adult` з посиланнями на Terms і Privacy відкритого сайту (картка 69,
`_legal`); `SITE_URL` порожнє — рядка немає.

Вхід через сервіс (картка 80; `services`): над `#actions` (видно й без скрипта) — на кожен сервіс
`auth/accounts.py: SIGNIN_PROVIDERS`, для якого є ID програми в config, звичайна форма `POST /signin/СЕРВІС` з
прихованим полем (тут — `flow`, та сама печатка) і обведеною кнопкою «Continue with …» (першою — «Continue with
Google», картка 84); жодного сервісу — сторінка як була. Instagram входу не має. `/signin` (`pages/session.py`) ставить ті самі кнопки з полем `journey` (печатка з `next`, картка 82). Після входу
через сервіс — 303 на адресу програми з кодом (`issued`), як після passkey. Не вдалося, а запит ще чекає (картка 85,
`declined`) — та сама сторінка 400 з `<main data-code="rejection" data-provider="СЕРВІС">` і реченням `said` над
кнопками сервісів (`role=alert`, поза `#status`, тож скрипт його не стирає): «Sign-in with {сервіс} was cancelled.»
(людина скасувала, `auth/accounts.py: CANCELLED`) чи «Sign-in with {сервіс} didn’t work. Try again, or use another
way below.»; запиту вже немає — «Sign-in failed» (`rejected`).

Назва — чужий текст (`client_name`): лише тут, очищена й екранована. Інших слів, крім `pages/words.py`, немає.
Параметри запиту — у прихованому полі `flow` (`auth/flow.py: seal`); `data-lifetime` форми — скільки секунд діє
печатка, `data-base` — звідки скрипт бере параметри й куди шле форму (`/passkey`; сторінка коду для Muse — `/connect`,
`pages/muse.py`). Блок від рядка стану до скрипту — `actions(печатка, основа)`, спільний для обох сторінок. Кнопки — `static/passkey.js` (без сторонніх бібліотек). Сама сторінка нічого не пише ні в базу, ні в
журнал. Відмова authorize (`refused`) і відмова passkey (`rejected`) — сторінки 400 `pages/frame.py: refusal`.
"""

import html
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

from starlette.responses import HTMLResponse, Response

from vitryny.auth import accounts
from vitryny.auth.authorize import Flow
from vitryny.auth.flow import LIFETIME, seal
from vitryny.auth.passkey import Created
from vitryny.base import config
from vitryny.out.encode import redirect_response
from vitryny.out.errors import ErrorCode
from vitryny.out.texts import Fixed
from vitryny.out.values import Echo, Link, Secret
from vitryny.pages import frame
from vitryny.pages.words import WORDS

NAME_SHOWN = 40  # знаків назви програми в заголовку
# Шляхи Terms і Privacy на відкритому сайті (`jobs/site/frame.py`, картка 69): `pages` не імпортує `jobs`.
TERMS_PATH = "/terms"
PRIVACY_PATH = "/privacy"
_SCRIPT = (Path(__file__).parent / "static" / "passkey.js").read_bytes()
_LOOPBACK = frozenset({"127.0.0.1", "localhost"})
# Знаки, що прибираються з назви: керівні, форматні (bidi), приватні, сурогати, розділювачі рядків і абзаців.
_DROP_CATEGORIES = frozenset({"Cc", "Cf", "Co", "Cs", "Zl", "Zp"})
# Лапки (назва стоїть у наших “…”), «·» (читач екрана вимовляє), «/», «\», «:» і схожі на них, знаки, схожі на
# крапку: з ними назва вдає адресу чи шлях (CIMD draft-03, 10.6 і 10.10).
_DROP = frozenset(
    "\"'`«»„“”‟‘’‚‛‹›〝〞〟＂＇"
    "/\\:"
    "∕⁄⧸／＼⧵﹨∶꞉：﹕"
    "·•‧∙⋅・･·᛫⸱⸳܁܂․‥…﹒．｡。"
)
_STATES = (
    "preparing",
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
    """Назва програми для заголовка: без знаків `_DROP_CATEGORIES` і `_DROP`, тоді NFKC і та сама чистка ще раз,
    пробіли — по одному; довша за `NAME_SHOWN` — перші 39 знаків без пробілу в кінці й «…».

    Друга чистка — бо NFKC робить з «…», «．», «․» ASCII-крапки, яких `_DROP` не ловить («evil．com» — «evilcom»), а
    з повноширинних літер — звичайні («ＣｈａｔＧＰＴ» — «ChatGPT»). Нічого не лишилося — None (заголовок «An app is
    connecting…»).
    """
    if name is None:
        return None
    text = " ".join(_clean(unicodedata.normalize("NFKC", _clean(name))).split())
    if len(text) > NAME_SHOWN:
        text = text[: NAME_SHOWN - 1].rstrip() + "…"
    return text or None


def _clean(name: str) -> str:
    """Без знаків `_DROP` і `_DROP_CATEGORIES`; пробільні знаки — звичайний пробіл."""
    kept: list[str] = []
    for ch in name:
        if ch.isspace():
            kept.append(" ")
        elif ch not in _DROP and unicodedata.category(ch) not in _DROP_CATEGORIES:
            kept.append(ch)
    return "".join(kept)


def shown_host(uri: str) -> str | None:
    """Хост адреси для людини: лише ASCII, без порту, шляху й запиту, малими літерами. 127.0.0.1 і localhost — None
    («this device»). Адреса не розбирається — порожній рядок (адреси сюди доходять уже перевірені `auth`)."""
    try:
        host = urlsplit(uri).hostname or ""
    except ValueError:
        host = ""
    host = host.encode("ascii", "ignore").decode("ascii")
    return None if host in _LOOPBACK else host


def page(flow: Flow, service: tuple[str, bool] | None = None) -> HTMLResponse:
    """200: сторінка входу для доброго запиту; `service` — сервіс, вхід через який щойно не вдався, і чи людина
    скасувала (картка 85): тоді 400 з реченням `said`."""
    name = shown_name(flow.client_name)
    title = frame.word("login.title_nameless") if name is None else frame.word("login.title", name=name)
    redirect_uri = str(flow.redirect_uri.value)
    back = shown_host(redirect_uri)
    program = back if flow.client_host is None else shown_host("https://" + flow.client_host + "/")
    lines = [f"<h1>{title}</h1>", f"<p>{_host('login.address', program)}</p>"]
    if program != back:
        lines.append(f"<p>{_host('login.returns', back)}</p>")
    sealed = seal(flow)
    block = actions(sealed, "/passkey")
    adult = _legal()
    if adult is not None:
        block.insert(block.index("</div>") + 1, adult)
    at = block.index('<div id="actions" hidden>')
    block[at:at] = ([said(*service)] if service is not None else []) + services("flow", sealed)
    lines += [
        f"<p>{frame.word('login.stranger' if back is not None else 'login.stranger_local')}</p>",
        f"<p>{frame.word('login.sentence')}</p>",
        *block,
    ]
    if service is None:
        return HTMLResponse(frame.document("\n".join(lines) + "\n"), headers=frame.HEADERS)
    main = f'<main data-code="{ErrorCode.REJECTION.value}" data-provider="{html.escape(service[0], quote=True)}">'
    return HTMLResponse(frame.document("\n".join(lines) + "\n", main), status_code=400, headers=frame.HEADERS)


def said(provider: str, cancelled: bool) -> str:
    """Речення після невдалого входу через сервіс (картка 85): скасовано людиною — `login.service_cancelled`, інакше
    `login.service_failed`; `{name}` — назва сервісу."""
    key = "login.service_cancelled" if cancelled else "login.service_failed"
    name = WORDS[f"accounts.name_{provider}"]
    return f'<p id="said" role="alert" tabindex="-1">{frame.word(key, name=name)}</p>'


def actions(sealed: str, base: str) -> list[str]:
    """Рядок стану, сховані «Copy address», адреса й «Start again», дві кнопки passkey, рядки станів, `noscript`,
    форма з печаткою `sealed` (`data-base` — `base`) і `static/passkey.js`."""
    return [
        '<p id="status" role="status" tabindex="-1"></p>',
        f'<p><button type="button" id="copy" class="secondary" hidden>{frame.word("login.copy")}</button></p>',
        '<p id="address" class="address" hidden></p>',
        f'<p><button type="button" id="restart" class="primary" hidden>{frame.word("login.restart")}</button></p>',
        '<div id="actions" hidden>',
        f'<p><button type="button" id="create" class="primary">{frame.word("login.create")}</button></p>',
        f'<p class="hint">{frame.word("login.how")} {frame.word("login.one_key")}</p>',
        f'<p class="ask">{frame.word("login.existing_ask")}</p>',
        f'<p><button type="button" id="existing" class="secondary">{frame.word("login.existing")}</button></p>',
        "</div>",
        *(f'<p hidden data-state="{state}">{frame.word("login." + state)}</p>' for state in _STATES),
        f"<noscript><p>{frame.word('login.noscript')}</p></noscript>",
        f'<form id="login" method="post" action="{base}/new" data-lifetime="{LIFETIME}" data-base="{base}">',
        f'<input type="hidden" name="flow" value="{sealed}">',
        '<input type="hidden" name="ceremony" value="">',
        '<input type="hidden" name="credential" value="">',
        "</form>",
        '<script src="/static/passkey.js"></script>',
    ]


def services(field: str, value: str, skip: str | None = None) -> list[str]:
    """Кнопки «Continue with …» (картка 80): на кожен ввімкнений сервіс входу — форма `POST /signin/СЕРВІС` з
    прихованим полем `field` = `value` (`flow` — печатка запиту authorize, `journey` — печатка шляху сторінок,
    `adding` — печатка незнайомого акаунта, картка 88); `skip` — сервіс без кнопки (незнайомого акаунта); немає — []."""
    lines: list[str] = []
    for provider in accounts.SIGNIN_PROVIDERS:
        if not accounts.available(provider) or provider == skip:
            continue
        lines += [
            f'<form method="post" action="/signin/{provider}">',
            f'<input type="hidden" name="{field}" value="{html.escape(value, quote=True)}">',
            f'<p><button type="submit" class="secondary">{frame.word(f"login.continue_{provider}")}</button></p>',
            "</form>",
        ]
    return lines


def issued(created: Created) -> Response:
    """303 на адресу програми: `code`, `state` (якщо був) і `iss` — адреса сервера (RFC 9207); після passkey і після
    входу через сервіс."""
    query: dict[str, Fixed | Echo | Secret | Link] = {"code": created.code}
    if created.state is not None:
        query["state"] = created.state
    query["iss"] = Link("")
    return redirect_response(created.redirect, query, 303)


def refused(error: Fixed) -> HTMLResponse:
    """400 без переходу: програму не впізнано (`invalid_client`) чи неправильний запит (решта кодів authorize)."""
    client = error.text == Fixed("oauth.error.invalid_client").text
    return frame.refusal(error.text, "client" if client else "request")


def rejected() -> HTMLResponse:
    """400 `rejection`: печатка застаріла, ключ не прийнято чи невідомий — «Sign-in failed», нічого не створено."""
    return frame.refusal(ErrorCode.REJECTION.value, "login")


def script() -> Response:
    """`/static/passkey.js` сторінки входу."""
    return Response(_SCRIPT, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _legal() -> str | None:
    """`login.adult` з посиланнями на `SITE_URL` + `/terms` і `/privacy`; `SITE_URL` порожнє — None.

    Як `_host`: слово без значень, а `{terms}` і `{privacy}` міняються тут на посилання зі словами `WORDS`.
    """
    site = config.load().site_url
    if not site:
        return None
    terms = f'<a href="{html.escape(site + TERMS_PATH, quote=True)}">{frame.word("login.terms_link")}</a>'
    privacy = f'<a href="{html.escape(site + PRIVACY_PATH, quote=True)}">{frame.word("login.privacy_link")}</a>'
    return f'<p class="legal">{frame.word("login.adult").replace("{terms}", terms).replace("{privacy}", privacy)}</p>'


def _host(key: str, host: str | None) -> str:
    """«App address» чи «Returns to» з хостом жирним (`<strong>`) або «this device».

    `frame.word` екранує значення, тож тег через значення не передається: слово береться без значень, а `{host}`
    міняється тут на `<strong>` з екранованим хостом (чи сирим «this device» з `WORDS` — щоб не екранувати двічі).
    """
    shown = WORDS["login.this_device"] if host is None else html.escape(host, quote=True)
    return frame.word(key).replace("{host}", f"<strong>{shown}</strong>")
