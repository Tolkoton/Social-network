"""Маршрути сервера. Відповідь для agent — `out.encode` (`json_response`, `redirect_response`); сторінка для людини — `pages`.

`PUB_ROUTES` — будівник сайту `vitryny-pub` (картка 65, `web/app.py: create_pub_app`): лише `POST /jobs/site` від
Cloud Scheduler. `jobs/site/run.py: run(scheduled=True)` у потоці: `busy`, `unchanged`, `released` — 200 із записом
`Result`; `needs_full` — 409 із записом (весь сайт складає оператор: `vn site build --full --at dev`); `exposed`,
збій Hosting і порожні `SITE_*` — 500 `fault`. У вивід сервера — рядок зі станом і числами, без шляхів.

`POST /jobs/night` (картка 47) — нічна робота `jobs/night.py: run` від Cloud Scheduler на відкритому сервісі, тож
викликача сервер перевіряє сам: лише `Authorization: Bearer` з OIDC token Google
(`google.oauth2.id_token.verify_oauth2_token`): `aud` — `BASE_URL` + `/jobs/night`, `email` — `SCHEDULER_SA`,
`email_verified`. Порожні `SCHEDULER_SA` чи `BASE_URL`, немає заголовка, не той token — 401 `token`; ключів Google не
отримано — 500 `fault`. Тіло запиту не читається. Відповідь — числа ночі (`Counts.record`), той самий рядок — у вивід.
"""

import logging
import sys
from collections.abc import Callable, Mapping

from google.auth import exceptions as auth_exceptions
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from vitryny.auth import metadata, passkey, token
from vitryny.auth.authorize import check
from vitryny.auth.refusal import Refusal
from vitryny.auth.register import register as register_client
from vitryny.base import config
from vitryny.cards import upload
from vitryny.jobs import night
from vitryny.jobs.site import hosting
from vitryny.jobs.site import run as site_run
from vitryny.mcp.server import endpoint as mcp_endpoint
from vitryny.out.encode import Value, encode, json_response
from vitryny.out.errors import ErrorCode, refusal_record
from vitryny.out.errors import Refusal as OutRefusal
from vitryny.out.texts import Fixed
from vitryny.out.values import Link
from vitryny.pages import accounts, agents, chat, delete, frame, login, muse, view
from vitryny.pages import session as page_session
from vitryny.retrieval.client import RetrievalFailed
from vitryny.settings.start import ARMOR_MAX_IMAGE_BYTES
from vitryny.store import db


async def protected_resource(request: Request) -> Response:
    """Метадані захищеного ресурсу, RFC 9728."""
    record: Value = {
        "resource": Link("/mcp"),
        "authorization_servers": (Link(""),),
        "bearer_methods_supported": (Fixed("oauth.bearer_method.header"),),
    }
    return json_response(record)


async def authorization_server(request: Request) -> Response:
    """Метадані сервера входу, RFC 8414."""
    return json_response(metadata.record())


async def register(request: Request) -> Response:
    """Реєстрація програми agent, RFC 7591; база — у потоці, щоб не тримати цикл подій."""
    answer = await run_in_threadpool(register_client, await request.body())
    return json_response(answer.record, answer.status)


async def token_endpoint(request: Request) -> Response:
    """Обмін коду чи refresh token на пару token, RFC 6749; відповідь і відмова — з `Cache-Control: no-store`."""
    answer = await run_in_threadpool(token.exchange, await request.body())
    return json_response(answer.record, answer.status, {"Cache-Control": Fixed("http.cache.no_store")})


async def authorize(request: Request) -> Response:
    """Вхід програми agent, RFC 6749: сторінка входу або сторінка відмови 400 — без переходу (RFC 9700, 4.11.2)."""
    result = await run_in_threadpool(check, request.query_params.multi_items())
    if isinstance(result, Refusal):
        return login.refused(result.error)
    return login.page(result)


async def passkey_options(request: Request) -> Response:
    """Параметри створення passkey для сторінки входу; печатка `flow` не годиться — 400 `rejection`."""
    record = await run_in_threadpool(passkey.options, await request.body())
    if record is None:
        return json_response(refusal_record(OutRefusal(ErrorCode.REJECTION)), 400)
    return json_response(record)


async def passkey_new(request: Request) -> Response:
    """Відповідь телефона: 303 на адресу програми з одноразовим `code`, `state` і `iss` або сторінка `rejection`."""
    created = await run_in_threadpool(passkey.new, await request.body())
    if created is None:
        return login.rejected()
    return login.issued(created)


async def passkey_existing_options(request: Request) -> Response:
    """Параметри входу passkey-ем до наявної вітрини; печатка `flow` не годиться — 400 `rejection`."""
    record = await run_in_threadpool(passkey.existing_options, await request.body())
    if record is None:
        return json_response(refusal_record(OutRefusal(ErrorCode.REJECTION)), 400)
    return json_response(record)


async def passkey_known(request: Request) -> Response:
    """Чи знає сервер ключ (`{"known": …}`) — до відправки форми входу; печатка `flow` не годиться — 400 `rejection`."""
    record = await run_in_threadpool(passkey.known, await request.body())
    if record is None:
        return json_response(refusal_record(OutRefusal(ErrorCode.REJECTION)), 400)
    return json_response(record)


async def passkey_existing(request: Request) -> Response:
    """Підпис passkey: 303 з `code`, `state` і `iss` для тієї самої вітрини; невідомий, вітрина не active чи поганий
    підпис — сторінка `rejection`."""
    entered = await run_in_threadpool(passkey.existing, await request.body())
    if entered is None or isinstance(entered, passkey.Missing | passkey.Inactive):
        return login.rejected()
    return login.issued(entered)


async def connect_page(request: Request) -> Response:
    """Код для Muse: та сама сторінка входу без OAuth; рядок запиту не читається."""
    return await run_in_threadpool(muse.page)


async def connect_options(request: Request) -> Response:
    """Параметри створення passkey для `/connect`; печатка не годиться — 400 `rejection`."""
    return _options(await run_in_threadpool(passkey.connect_options, await request.body()))


async def connect_existing_options(request: Request) -> Response:
    """Параметри входу passkey-ем для `/connect`; печатка не годиться — 400 `rejection`."""
    return _options(await run_in_threadpool(passkey.connect_existing_options, await request.body()))


async def connect_known(request: Request) -> Response:
    """Чи знає сервер ключ — для `/connect`; печатка не годиться — 400 `rejection`."""
    return _options(await run_in_threadpool(passkey.connect_known, await request.body()))


async def connect_new(request: Request) -> Response:
    """Нова вітрина й код для Muse: сторінка коду (200, `no-store`) або сторінка `rejection`."""
    keyed = await run_in_threadpool(passkey.connect_new, await request.body())
    return login.rejected() if keyed is None else muse.issued(keyed)


async def connect_existing(request: Request) -> Response:
    """Наявна вітрина й код для Muse: сторінка коду (200, `no-store`) або сторінка `rejection`."""
    keyed = await run_in_threadpool(passkey.connect_existing, await request.body())
    return muse.issued(keyed) if isinstance(keyed, passkey.Keyed) else login.rejected()


def _options(record: Value | None) -> Response:
    if record is None:
        return json_response(refusal_record(OutRefusal(ErrorCode.REJECTION)), 400)
    return json_response(record)


async def signin_page(request: Request) -> Response:
    """Вхід на сторінки під ключем: сторінка з кнопкою passkey і печаткою на `next`."""
    return await run_in_threadpool(page_session.page, request)


async def signin(request: Request) -> Response:
    """Підпис passkey: 303 на `next` з cookie сесії або сторінка входу 400 (`absence`, `rejection`); зі сторінки
    «Sign in to add …» (картка 88) — ще й незнайомий акаунт до вітрини ключа."""
    body = await request.body()
    return await run_in_threadpool(accounts.signin, request, body)


async def apps_page(request: Request) -> Response:
    """«Your apps»: без сесії — 302 на `/signin?next=/agents`."""
    return await run_in_threadpool(agents.page, request)


async def passkey_add(request: Request) -> Response:
    """Ще один ключ вітрини сесії: 303 на `/agents` або сторінка 400 `rejection`; без сесії — 302 на вхід."""
    body = await request.body()
    return await run_in_threadpool(agents.add, request, body)


async def apps_off(request: Request) -> Response:
    """Вимкнути програму вітрини сесії: 303 на `/agents`, сторінка входу `token` чи відмова `absence` (400)."""
    body = await request.body()
    return await run_in_threadpool(agents.off, request, body)


async def accounts_page(request: Request) -> Response:
    """«Connected accounts» (картка 74): без сесії — 302 на `/signin?next=/accounts`."""
    return await run_in_threadpool(accounts.page, request)


async def signin_service(request: Request) -> Response:
    """Вхід через сервіс (картка 80): 303 на authorize сервісу, 404 `absence` чи сторінка відмови входу."""
    body = await read_capped(request, passkey.FORM_MAX)
    return await run_in_threadpool(accounts.begin, request, str(request.path_params["provider"]), body)


async def signin_choice(request: Request) -> Response:
    """Сторінка вибору незнайомого акаунта (картка 88): `new` — нова вітрина, `add` — «Sign in to add …»."""
    body = await read_capped(request, passkey.FORM_MAX)
    provider, how = str(request.path_params["provider"]), str(request.path_params["how"])
    return await run_in_threadpool(accounts.choose, request, provider, how, body)


async def accounts_connect(request: Request) -> Response:
    """Підключити сервіс: 303 на authorize сервісу чи на `/accounts`, вхід `token` чи 404 `absence`."""
    body = await request.body()
    return await run_in_threadpool(accounts.connect, request, str(request.path_params["provider"]), body)


async def accounts_callback(request: Request) -> Response:
    """Повернення від сервісу: 303 на `/accounts` чи сторінка `taken` (409) / `refused` (400)."""
    return await run_in_threadpool(accounts.callback, request, str(request.path_params["provider"]))


async def accounts_off(request: Request) -> Response:
    """Відключити сервіс: 303 на `/accounts`, вхід `token` чи відмова `absence`."""
    body = await request.body()
    return await run_in_threadpool(accounts.off, request, str(request.path_params["provider"]), body)


async def accounts_merge(request: Request) -> Response:
    """Злити двійника у вітрину сесії (картка 89): `/accounts` з підсумком, вхід `token` чи 404 `absence`."""
    body = await read_capped(request, passkey.FORM_MAX)
    return await run_in_threadpool(accounts.merge_twin, request, str(request.path_params["provider"]), body)


async def delete_page(request: Request) -> Response:
    """Видалити себе (картка 56): без сесії — 302 на `/signin?next=/showcase/delete`, із сесією — підтвердження."""
    return await run_in_threadpool(delete.page, request)


async def delete_options(request: Request) -> Response:
    """Параметри свіжого passkey для видалення: JSON або 400 `token`."""
    body = await request.body()
    return await run_in_threadpool(delete.options, request, body)


async def delete_confirm(request: Request) -> Response:
    """Видалити вітрину без passkey (картка 87): 303 на сервіс входу чи назад на сторінку, вхід `token` чи 404."""
    body = await request.body()
    return await run_in_threadpool(delete.confirm, request, str(request.path_params["provider"]), body)


async def delete_showcase(request: Request) -> Response:
    """Видалення свіжим passkey: екран «видалено», сторінка з кодом, вхід `token` чи відмова (`state`, `fault`)."""
    body = await request.body()
    return await run_in_threadpool(delete.delete, request, body)


async def card_page(request: Request) -> Response:
    """Сторінка оригіналу картки (картка 40): 404 `absence`, без сесії — 302 на `/signin?next=/v/…`, із сесією — 200."""
    return await run_in_threadpool(view.page, request, str(request.path_params["secret"]))


async def card_picture(request: Request) -> Response:
    """Малюнок картки (картка 44) лише під сесією passkey: байти з оригіналів, тип формату, `no-store`, `noindex`."""
    secret, h = str(request.path_params["secret"]), str(request.path_params["h"])
    return await run_in_threadpool(view.picture, request, secret, h)


async def card_picture_add(request: Request) -> Response:
    """Форма «Add a picture» сторінки `/v/…` (картка 44): та сама сторінка з підсумком у `#status`."""
    body = await read_capped(request, ARMOR_MAX_IMAGE_BYTES + view.FORM_OVERHEAD)
    return await view.add(request, str(request.path_params["secret"]), body)


async def card_data(request: Request) -> Response:
    """Дані картки для віконця MCP Apps (картка 57): `GET` із сесією чи `POST` з відповіддю passkey → JSON для людини;
    404 `absence`, 401 `token`; тіло `POST` — не більше `passkey.FORM_MAX` і одного байта."""
    secret = str(request.path_params["secret"])
    body = await read_capped(request, passkey.FORM_MAX) if request.method == "POST" else None
    return await run_in_threadpool(view.data, request, secret, body)


async def card_data_options(request: Request) -> Response:
    """Параметри passkey для віконця (картка 57): порожня форма → challenge, rp id і печатка; 404 `absence`."""
    body = await read_capped(request, passkey.FORM_MAX)
    return await run_in_threadpool(view.data_options, str(request.path_params["secret"]), body)


async def chat_page(request: Request) -> Response:
    """Чат прийнятого запиту (картка 53): 404 `absence`, без сесії — 302 на `/signin?next=/chat/r-…`, відмова сторони
    чи стану, із сесією сторони — 200."""
    return await run_in_threadpool(chat.page, request, str(request.path_params["number"]))


async def chat_post(request: Request) -> Response:
    """Повідомлення в чат (картка 53): тіло — не більше `chat.FORM_MAX` і одного байта."""
    body = await read_capped(request, chat.FORM_MAX)
    return await chat.post(request, str(request.path_params["number"]), body)


async def upload_put(request: Request) -> Response:
    """`PUT /u/РЯДОК` (картка 44): тіло — файл малюнка; читається не більше межі Model Armor й одного байта."""
    body = await read_capped(request, ARMOR_MAX_IMAGE_BYTES)
    result = await run_in_threadpool(upload.put, str(request.path_params["secret"]), body)
    if isinstance(result, OutRefusal):
        status = 413 if result.code == ErrorCode.SIZE else 500 if result.code == ErrorCode.FAULT else 400
        return json_response(refusal_record(result), status)
    return json_response(result)


async def read_capped(request: Request, limit: int) -> bytes:
    """Тіло запиту, але не більше `limit` + 1 байт: решту не читаємо (довше за межу — і так `size`)."""
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        chunks.append(chunk)
        size += len(chunk)
        if size > limit:
            break
    return b"".join(chunks)[: limit + 1]


async def signin_script(request: Request) -> Response:
    return page_session.script()


async def delete_script(request: Request) -> Response:
    return delete.script()


async def chat_script(request: Request) -> Response:
    return chat.script()


async def picture_script(request: Request) -> Response:
    return view.script()


async def apps_script(request: Request) -> Response:
    return agents.script()


async def muse_script(request: Request) -> Response:
    return muse.script()


async def passkey_script(request: Request) -> Response:
    return login.script()


async def page_style(request: Request) -> Response:
    return frame.style()


async def robots(request: Request) -> Response:
    return frame.robots()


_log = logging.getLogger("vitryny.web")
_SITE_STATUS = {site_run.BUSY: 200, site_run.UNCHANGED: 200, site_run.RELEASED: 200, site_run.NEEDS_FULL: 409}


async def site_job(request: Request) -> Response:
    """Запуск будівника сайту (Cloud Scheduler щохвилини): стан і числа або 500 `fault`."""
    try:
        result = await run_in_threadpool(site_run.run, False, False, True)
    except hosting.HostingFailed as failed:
        _log.error("site: Hosting %s", failed.code if failed.code is not None else type(failed).__name__)
        return json_response(refusal_record(OutRefusal(ErrorCode.FAULT)), 500)
    except (site_run.SiteRefused, config.ConfigRefused) as refused:
        _log.error("site: %s", type(refused).__name__)
        return json_response(refusal_record(OutRefusal(ErrorCode.FAULT)), 500)
    except RetrievalFailed as failed:
        # Схожі й правило noindex сторінки картки (картка 66): нічого не викладено, наступний запуск повторить.
        _log.error("site: Agent Retrieval %s", failed)
        return json_response(refusal_record(OutRefusal(ErrorCode.FAULT)), 500)
    # Рядок JSON у stdout, як у `/mcp`: стан і числа, без шляхів.
    sys.stdout.buffer.write(encode(result.record()) + b"\n")
    sys.stdout.flush()
    status = _SITE_STATUS.get(result.state)
    if status is None:
        return json_response(refusal_record(OutRefusal(ErrorCode.FAULT)), 500)
    return json_response(result.record(), status)


NIGHT_PATH = "/jobs/night"
_BEARER = "Bearer "
# verify_oauth2_token у google-auth без анотацій; тут він названий з типом, який має насправді.
_verify: Callable[[str, GoogleRequest, str], Mapping[str, object]] = id_token.verify_oauth2_token


class _KeysUnreached(Exception):
    """Ключів Google для перевірки OIDC token не отримано (мережа): це не поганий token, а збій."""


def _scheduler(authorization: str | None) -> bool:
    """Чи це OIDC token Google від `SCHEDULER_SA` для `BASE_URL` + `/jobs/night`; ключів не отримано —
    `_KeysUnreached`."""
    settings = config.load()
    if not settings.scheduler_sa or not settings.base_url or authorization is None:
        return False
    if not authorization.startswith(_BEARER):
        return False
    try:
        claims = _verify(authorization[len(_BEARER) :], GoogleRequest(), settings.base_url + NIGHT_PATH)
    except auth_exceptions.TransportError:
        raise _KeysUnreached() from None
    except (ValueError, auth_exceptions.GoogleAuthError):
        return False
    return claims.get("email") == settings.scheduler_sa and claims.get("email_verified") is True


def _night() -> night.Counts:
    with db.connect() as conn, db.transaction(conn) as tx:
        return night.run(tx)


async def night_job(request: Request) -> Response:
    """Нічна робота (Cloud Scheduler щоночі): числа ночі, 401 `token` чи 500 `fault`."""
    try:
        allowed = await run_in_threadpool(_scheduler, request.headers.get("authorization"))
    except _KeysUnreached:
        _log.error("night: ключів Google не отримано")
        return json_response(refusal_record(OutRefusal(ErrorCode.FAULT)), 500)
    except config.ConfigRefused as refused:
        _log.error("night: %s", type(refused).__name__)
        return json_response(refusal_record(OutRefusal(ErrorCode.FAULT)), 500)
    if not allowed:
        return json_response(refusal_record(OutRefusal(ErrorCode.TOKEN)), 401)
    counts = await run_in_threadpool(_night)
    sys.stdout.buffer.write(encode(counts.record()) + b"\n")
    sys.stdout.flush()
    return json_response(counts.record())


PUB_ROUTES: list[BaseRoute] = [Route("/jobs/site", site_job, methods=["POST"])]


ROUTES: list[BaseRoute] = [
    # Усі методи йдуть в обробник: GET і решта — 405 `absence` з рядком у виводі сервера.
    Route("/mcp", mcp_endpoint, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]),
    Route("/.well-known/oauth-protected-resource", protected_resource, methods=["GET"]),
    Route("/.well-known/oauth-protected-resource/mcp", protected_resource, methods=["GET"]),
    Route("/.well-known/oauth-authorization-server", authorization_server, methods=["GET"]),
    Route("/register", register, methods=["POST"]),
    Route("/authorize", authorize, methods=["GET"]),
    Route("/token", token_endpoint, methods=["POST"]),
    Route("/passkey/new/options", passkey_options, methods=["POST"]),
    Route("/passkey/new", passkey_new, methods=["POST"]),
    Route("/passkey/existing/options", passkey_existing_options, methods=["POST"]),
    Route("/passkey/existing/known", passkey_known, methods=["POST"]),
    Route("/passkey/existing", passkey_existing, methods=["POST"]),
    Route("/connect", connect_page, methods=["GET"]),
    Route("/connect/new/options", connect_options, methods=["POST"]),
    Route("/connect/new", connect_new, methods=["POST"]),
    Route("/connect/existing/options", connect_existing_options, methods=["POST"]),
    Route("/connect/existing/known", connect_known, methods=["POST"]),
    Route("/connect/existing", connect_existing, methods=["POST"]),
    Route("/signin", signin_page, methods=["GET"]),
    Route("/signin", signin, methods=["POST"]),
    Route("/signin/{provider}", signin_service, methods=["POST"]),
    Route("/signin/{provider}/{how}", signin_choice, methods=["POST"]),
    Route("/agents", apps_page, methods=["GET"]),
    Route("/agents/off", apps_off, methods=["POST"]),
    Route("/passkey/add", passkey_add, methods=["POST"]),
    Route("/accounts", accounts_page, methods=["GET"]),
    Route("/accounts/{provider}", accounts_connect, methods=["POST"]),
    Route("/accounts/{provider}/callback", accounts_callback, methods=["GET"]),
    Route("/accounts/{provider}/off", accounts_off, methods=["POST"]),
    Route("/accounts/{provider}/merge", accounts_merge, methods=["POST"]),
    Route("/showcase/delete", delete_page, methods=["GET"]),
    Route("/showcase/delete/options", delete_options, methods=["POST"]),
    Route("/showcase/delete/{provider}", delete_confirm, methods=["POST"]),
    Route("/showcase/delete", delete_showcase, methods=["POST"]),
    Route("/v/{secret}", card_page, methods=["GET"]),
    Route(NIGHT_PATH, night_job, methods=["POST"]),
    Route("/v/{secret}", card_picture_add, methods=["POST"]),
    # Раніше за `/v/{secret}/{h}`: інакше `GET /v/…/data` пішов би як малюнок.
    Route("/v/{secret}/data", card_data, methods=["GET", "POST"]),
    Route("/v/{secret}/data/options", card_data_options, methods=["POST"]),
    Route("/v/{secret}/{h}", card_picture, methods=["GET"]),
    Route("/u/{secret}", upload_put, methods=["PUT"]),
    Route("/chat/{number}", chat_page, methods=["GET"]),
    Route("/chat/{number}", chat_post, methods=["POST"]),
    Route("/static/passkey.js", passkey_script, methods=["GET"]),
    Route("/static/signin.js", signin_script, methods=["GET"]),
    Route("/static/apps.js", apps_script, methods=["GET"]),
    Route("/static/muse.js", muse_script, methods=["GET"]),
    Route("/static/picture.js", picture_script, methods=["GET"]),
    Route("/static/chat.js", chat_script, methods=["GET"]),
    Route("/static/delete.js", delete_script, methods=["GET"]),
    Route("/static/page.css", page_style, methods=["GET"]),
    Route("/robots.txt", robots, methods=["GET"]),
]
