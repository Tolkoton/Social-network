"""`vn` — команда оператора. Профіль `--at local|dev` (до чи після підкоманди): [env] з deploy/ПРОФІЛЬ.toml і .env з кореня йдуть у змінні середовища, [ops] ops_account — у IMPERSONATE_SA."""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets as random
import sys
import threading
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Self
from urllib.parse import parse_qs, urlsplit

import httpx
import psycopg
import uvicorn

from ops import passkey, ready
from vitryny.base import config
from vitryny.log.append import AppendRefused, append
from vitryny.log.types import EventType
from vitryny.log.verify import verify
from vitryny.out.values import Num
from vitryny.pages.words import WORDS
from vitryny.store import db, migrate
from vitryny.web.app import create_app

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ("local", "dev")
MCP_VERSION = "2026-07-28"
DEFAULT_REDIRECT = "http://127.0.0.1:8766/cb"
SIGNING_KEY_BYTES = 32
_AGENT_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_FLOW_FIELD = re.compile(r'name="flow" value="([A-Za-z0-9_.-]+)"')
_CODE = re.compile(r"[A-Za-z0-9_-]{43}")
BAD_ORIGIN = "https://zq7mark.invalid"


def main() -> None:
    parser = argparse.ArgumentParser(prog="vn", description="Команда оператора мережі вітрин.")
    parser.add_argument("--at", choices=PROFILES, default="local", help="профіль: local (типово) чи dev")
    at = argparse.ArgumentParser(add_help=False)
    at.add_argument("--at", choices=PROFILES, default=argparse.SUPPRESS, help="профіль: local (типово) чи dev")
    commands = parser.add_subparsers(dest="command", required=True)
    about = commands.add_parser(
        "about",
        parents=[at],
        help="профіль, адреса, регіон, база, назви ресурсів Google; дві перевірки відмови config.load",
    )
    about.add_argument("--ready", action="store_true", help="як vitryny-ops спитати Google, чи є кожен ресурс профілю")
    commands.add_parser(
        "serve", parents=[at], help="сервер create_app в uvicorn на хості й порті з BASE_URL, без журналу запитів"
    )
    call = commands.add_parser("call", parents=[at], help="запит до сервера: код, Location, Content-Type, тіло JSON")
    call.add_argument("method", metavar="МЕТОД", help="GET, POST, …")
    call.add_argument("path", metavar="ШЛЯХ", help="шлях від BASE_URL, з /")
    call.add_argument("--param", action="append", default=[], metavar="k=v", help="GET — рядок запиту, POST — форма")
    call.add_argument("--find", metavar="РЯДОК", help="чи є рядок у відповіді: «знайдено» чи «немає»")
    mcp = commands.add_parser(
        "mcp",
        parents=[at],
        help="запит до /mcp: tools/call для TOOL або --method М; код, WWW-Authenticate, тіло",
        usage="vn mcp TOOL 'JSON' [--as ІМ'Я] | vn mcp --method М 'JSON' [--as ІМ'Я]",
    )
    mcp.add_argument("first", metavar="TOOL", help="назва tool (або JSON, коли є --method)")
    mcp.add_argument("payload", nargs="?", metavar="JSON", help="аргументи tool чи params методу, об'єкт JSON")
    mcp.add_argument("--method", metavar="М", help="будь-який метод JSON-RPC із params із JSON")
    mcp.add_argument("--as", dest="agent", metavar="ІМ'Я", help="token з .cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json")
    oauth = commands.add_parser("oauth", help="вхід програми agent: register")
    oauth_commands = oauth.add_subparsers(dest="oauth_command", required=True)
    oauth_register = oauth_commands.add_parser(
        "register",
        parents=[at],
        help="POST /register (DCR): код і тіло; client_id — у .cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json",
    )
    oauth_register.add_argument("--name", required=True, metavar="ІМ'Я", help="ім'я програми: [a-z0-9_-], до 64 знаків")
    oauth_register.add_argument(
        "--redirect", default=DEFAULT_REDIRECT, metavar="АДРЕСА", help=f"адреса повернення (типово {DEFAULT_REDIRECT})"
    )
    login = commands.add_parser("login", help="вхід програми agent від реєстрації: new")
    login_commands = login.add_subparsers(dest="login_command", required=True)
    login_new = login_commands.add_parser(
        "new",
        parents=[at],
        help="реєстрація (як oauth register), PKCE і GET /authorize: код, Location, «знайдено» чи «немає» для слів сторінок;"
        " з --until code далі програмний passkey: номер a-… і «код отримано»",
    )
    login_new.add_argument("--name", required=True, metavar="ІМ'Я", help="ім'я програми: [a-z0-9_-], до 64 знаків")
    login_new.add_argument(
        "--until",
        required=True,
        choices=("page", "code"),
        help="до якого кроку йти: page — сторінка входу, code — passkey і одноразовий код",
    )
    login_new.add_argument(
        "--bad-origin", action="store_true", help=f"з --until code: clientData з чужим origin ({BAD_ORIGIN})"
    )
    login_new.add_argument("--pkce", choices=("S256", "plain"), default="S256", help="метод PKCE (типово S256)")
    login_new.add_argument(
        "--redirect", metavar="АДРЕСА", help=f"адреса в запиті authorize, інша за зареєстровану ({DEFAULT_REDIRECT})"
    )
    database = commands.add_parser("db", help="база: status чи migrate")
    database_commands = database.add_subparsers(dest="db_command", required=True)
    database_commands.add_parser(
        "status", parents=[at], help="версія PostgreSQL, база, ХОСТ:ПОРТ/БАЗА, застосовані, нові й змінені міграції"
    )
    database_commands.add_parser(
        "migrate",
        parents=[at],
        help="застосувати нові міграції: номери або «нового немає»; від 0002 — подія ops.migrated",
    )
    log = commands.add_parser("log", help="журнал подій: tail чи verify")
    log_commands = log.add_subparsers(dest="log_command", required=True)
    tail = log_commands.add_parser(
        "tail", parents=[at], help="останні рядки журналу: seq, at, type, showcase, refs, codes, nums, prev, hash"
    )
    tail.add_argument("count", nargs="?", type=_positive, default=20, metavar="N", help="скільки рядків (типово 20)")
    log_commands.add_parser(
        "verify", parents=[at], help="ланцюжок hash цілий чи перший зламаний seq; чи відкидає база UPDATE журналу"
    )
    args = parser.parse_args()
    try:
        secrets = _apply_profile(args.at)
    except ProfileRefused as refused:
        print(f"vn: {refused}", file=sys.stderr)
        sys.exit(2)
    if args.command == "about":
        sys.exit(_about(args.at, secrets, args.ready))
    if args.command == "serve":
        sys.exit(_serve())
    if args.command == "call":
        sys.exit(_call(args.at, args.method, args.path, args.param, args.find))
    if args.command == "mcp":
        sys.exit(_mcp(args.at, args.first, args.payload, args.method, args.agent))
    if args.command == "oauth":
        sys.exit(_oauth_register(args.at, args.name, args.redirect))
    if args.command == "login":
        sys.exit(_login_new(args.at, args.name, args.pkce, args.redirect, args.until, args.bad_origin))
    if args.command == "db":
        sys.exit(_db(args.db_command))
    if args.command == "log":
        sys.exit(_log(args.log_command, getattr(args, "count", 0)))


def _positive(text: str) -> int:
    """Ціле від 1 для argparse."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("N — ціле від 1") from None
    if value < 1:
        raise argparse.ArgumentTypeError("N — ціле від 1")
    return value


class ProfileRefused(Exception):
    """Профіль чи .env не годяться: немає файлу профілю, немає [env], .env не розбирається чи суперечить профілю."""


def _strings(profile: str, table: object, section: str) -> dict[str, str]:
    """Таблиця профілю, де всі значення — рядки; таблиці немає — порожньо."""
    if table is None:
        return {}
    if not isinstance(table, dict):
        raise ProfileRefused(f"у deploy/{profile}.toml [{section}] — не таблиця")
    for name, value in table.items():
        if not isinstance(value, str):
            raise ProfileRefused(f"у deploy/{profile}.toml [{section}] {name} — не рядок")
    return dict(table)


_ENV_NAME = re.compile(r"[A-Z][A-Z0-9_]*")


def _apply_profile(profile: str) -> dict[str, str]:
    """[env] з deploy/ПРОФІЛЬ.toml і рядки .env з кореня — у os.environ; DATABASE_URL — лише з .env (немає — порожньо).

    [ops] ops_account — у IMPERSONATE_SA. Повертає [secrets]: змінна → назва секрету (без значень).
    Та сама назва з різним значенням у профілі й .env — відмова: пріоритету немає, щоб розбіжність не сховалася.
    """
    path = ROOT / "deploy" / f"{profile}.toml"
    if not path.is_file():
        raise ProfileRefused(f"немає профілю deploy/{profile}.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("env"), dict):
        raise ProfileRefused(f"у deploy/{profile}.toml немає [env]")
    env = _strings(profile, data["env"], "env")
    secrets = _strings(profile, data.get("secrets"), "secrets")
    ops_account = _strings(profile, data.get("ops"), "ops").get("ops_account", "")
    if "IMPERSONATE_SA" in env:
        raise ProfileRefused("IMPERSONATE_SA — лише з [ops] ops_account")
    if ops_account:
        env["IMPERSONATE_SA"] = ops_account
    if "DATABASE_URL" in env:
        raise ProfileRefused("DATABASE_URL — лише в .env")
    dotenv = _read_dotenv(ROOT / ".env")
    for name, value in dotenv.items():
        if name in env and env[name] != value:
            raise ProfileRefused(f"{name} різна в .env і deploy/{profile}.toml")
    os.environ.update(env)
    os.environ.update(dotenv)
    os.environ["DATABASE_URL"] = dotenv.get("DATABASE_URL", "")
    if profile == "local" and not os.environ.get("SIGNING_KEY"):
        os.environ["SIGNING_KEY"] = _local_signing_key(ROOT / ".cache" / "vn" / "local" / "signing.key")
    return secrets


def _local_signing_key(path: Path) -> str:
    """Ключ підпису local: 32 випадкові байти у файлі з правами 600 (немає — створює); у змінну — base64url.

    Файл не того розміру чи з ширшими правами — ProfileRefused (без значення).
    """
    if not path.exists():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as file:
            file.write(random.token_bytes(SIGNING_KEY_BYTES))
    if path.stat().st_mode & 0o077:
        raise ProfileRefused(".cache/vn/local/signing.key — права ширші за 600")
    raw = path.read_bytes()
    if len(raw) != SIGNING_KEY_BYTES:
        raise ProfileRefused(f".cache/vn/local/signing.key — не {SIGNING_KEY_BYTES} байти")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _read_dotenv(path: Path) -> dict[str, str]:
    """Рядки НАЗВА=ЗНАЧЕННЯ з .env; порожні й з # пропущено; файлу немає — порожньо. Причини відмови без значень."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        if not sep or _ENV_NAME.fullmatch(name) is None:
            raise ProfileRefused(f"у .env рядок {number} не НАЗВА=ЗНАЧЕННЯ")
        if name in values:
            raise ProfileRefused(f"у .env {name} двічі")
        if value.startswith(('"', "'")):
            raise ProfileRefused(f"у .env {name} в лапках")
        values[name] = value
    return values


def _about(profile: str, secrets: dict[str, str], check_ready: bool) -> int:
    """Друкує середовище без секретів і дві відмови; код 1, якщо котрась не відбулася.

    З --ready далі питає Google як vitryny-ops (ops/ready.py); код 1, якщо чогось немає.
    """
    try:
        settings = config.load()
    except config.ConfigRefused as refused:
        print(f"профіль: {profile}")
        print(f"середовище не годиться: {refused}")
        return 1
    print(f"профіль: {profile}")
    print(f"BASE_URL: {settings.base_url or 'порожньо'}")
    print(f"регіон: {settings.region}")
    print(f"ARMOR_IMAGE_LOCATION: {settings.armor_image_location}")
    print(f"база: {_database(settings.database_url)}")
    print(f"проєкт: {settings.gcp_project or 'порожньо'}")
    print(f"Cloud SQL: {settings.cloudsql_instance or 'порожньо'}")
    print(f"база в Cloud SQL: {settings.db_name or 'порожньо'}")
    print(f"IAM-користувач бази: {settings.db_iam_user or 'порожньо'}")
    print(f"бакет карантину: {settings.quarantine_bucket or 'порожньо'}")
    print(f"бакет оригіналів: {settings.originals_bucket or 'порожньо'}")
    print(f"шаблон Model Armor: {settings.armor_template or 'порожньо'}")
    print(f"колекції: {', '.join(ready.collections(settings)) if settings.collection_prefix else 'порожньо'}")
    print(f"модель: {settings.embedding_model or 'порожньо'}")
    print(f"розмір вектора: {settings.embedding_dim or 'порожньо'}")
    for variable, secret in secrets.items():
        print(f"секрет {variable}: {secret}")
    print(f"до Google як: {settings.impersonate_sa or 'облікові дані середовища'}")
    code = 0
    for name, wrong in (("REGION", "us-central1"), ("ARMOR_IMAGE_LOCATION", "us")):
        try:
            config.load({**os.environ, name: wrong})
        except config.ConfigRefused as refused:
            print(f"відмова: {name}={wrong} — {refused}")
        else:
            print(f"не відмовила: {name}={wrong}")
            code = 1
    if check_ready:
        code = max(code, ready.run(settings, secrets))
    return code


def _database(url: str) -> str:
    """ХОСТ:ПОРТ/БАЗА без користувача й пароля, або «адреси ще немає»."""
    return db.address(url)


def _versions(versions: list[int]) -> str:
    return ", ".join(f"{version:04d}" for version in versions) or "немає"


MIGRATION_HI = 9999


def _migrated(tx: psycopg.Connection[tuple[object, ...]], version: int) -> None:
    """У транзакції міграції від 0002 (є таблиця event) — подія ops.migrated з її номером."""
    if version >= 2:
        append(tx, EventType.OPS_MIGRATED, nums={"migration": Num(version, 1, MIGRATION_HI)})


def _db(command: str) -> int:
    """vn db status | migrate. Помилку бази друкує лише класом і SQLSTATE: текст psycopg може нести рядок з'єднання."""
    return _with_db(f"vn db {command}", lambda conn: _db_status(conn) if command == "status" else _db_migrate(conn))


def _db_migrate(conn: psycopg.Connection[tuple[object, ...]]) -> int:
    new = migrate.apply(conn, then=_migrated)
    print(f"застосовано: {_versions(new)}" if new else "нового немає")
    return 0


def _log(command: str, count: int) -> int:
    """vn log tail [N] | verify."""
    return _with_db(
        f"vn log {command}", lambda conn: _log_tail(conn, count) if command == "tail" else _log_verify(conn)
    )


def _log_tail(conn: psycopg.Connection[tuple[object, ...]], count: int) -> int:
    """Останні count рядків за зростанням seq, по рядку на подію; час — в UTC; порожнє — «—»."""
    rows = conn.execute(
        "SELECT seq, at, type, showcase, refs, codes, nums, prev, hash FROM"
        " (SELECT * FROM event ORDER BY seq DESC LIMIT %s) AS last ORDER BY seq",
        (count,),
    ).fetchall()
    if not rows:
        print("журнал порожній")
        return 0
    for seq, at, type, showcase, refs, codes, nums, prev, digest in rows:
        moment = at.astimezone(UTC).isoformat() if isinstance(at, datetime) else "?"
        listed = [
            ",".join(str(item) for item in part) if isinstance(part, list) and part else "—" for part in (refs, codes)
        ]
        plain = json.dumps(nums, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        print(" ".join(str(part) for part in (seq, moment, type, showcase or "—", *listed, plain, prev, digest)))
    return 0


def _log_verify(conn: psycopg.Connection[tuple[object, ...]]) -> int:
    """Рядки й цілість ланцюжка; далі UPDATE рядка 1 у транзакції, яку тут же відкочено. Код 1 — злам чи UPDATE пройшов."""
    report = verify(conn)
    print(f"рядків: {report.rows}")
    print("ланцюжок цілий" if report.broken is None else f"перший зламаний seq: {report.broken}")
    code = 0 if report.broken is None else 1
    try:
        with db.transaction(conn) as tx:
            changed = tx.execute("UPDATE event SET type = type WHERE seq = 1").rowcount
            raise psycopg.Rollback()
    except psycopg.errors.RaiseException:
        print("UPDATE відкинуто")
        return code
    print("UPDATE пройшов" if changed else "UPDATE не перевірено: рядка 1 немає")
    return 1


def _with_db(name: str, run: Callable[[psycopg.Connection[tuple[object, ...]]], int]) -> int:
    """run(conn) на з'єднанні з базою; відмови — у stderr з кодом. Помилку бази — лише класом і SQLSTATE."""
    try:
        with db.connect() as conn:
            return run(conn)
    except config.ConfigRefused as refused:
        print(f"{name}: {refused}", file=sys.stderr)
        return 2
    except (db.DatabaseUnreachable, migrate.MigrationRefused, AppendRefused) as refused:
        print(f"{name}: {refused}", file=sys.stderr)
        return 1
    except psycopg.Error as error:
        print(f"{name}: помилка бази {type(error).__name__} {error.sqlstate or ''}".rstrip(), file=sys.stderr)
        return 1


def _db_status(conn: psycopg.Connection[tuple[object, ...]]) -> int:
    """Друкує версію PostgreSQL, базу, адресу, застосовані, нові й змінені міграції; код 1, якщо є змінені."""
    row = conn.execute("SELECT current_setting('server_version'), current_database()").fetchone()
    version, name = row if row is not None else ("невідомо", "невідомо")
    done = migrate.applied(conn)
    broken = migrate.changed(conn)
    print(f"PostgreSQL: {version}")
    print(f"база: {name}")
    print(f"адреса: {_database(config.load().database_url)}")
    print(f"застосовані: {_versions(done)}")
    print(f"нові: {_versions([m.version for m in migrate.known() if m.version not in done])}")
    print(f"змінені після застосування: {_versions(broken)}")
    return 1 if broken else 0


class Unservable(Exception):
    """З BASE_URL не взяти хост і порт."""


def _host_port() -> tuple[str, int]:
    """Хост і порт із BASE_URL (config.load); без порту чи з порожньою адресою — Unservable."""
    base_url = config.load().base_url
    if not base_url:
        raise Unservable("BASE_URL порожній")
    parts = urlsplit(base_url)
    if parts.hostname is None or parts.port is None:
        raise Unservable("у BASE_URL немає порту")
    return parts.hostname, parts.port


def _uvicorn_config(host: str, port: int, log_level: str) -> uvicorn.Config:
    """create_app в uvicorn без журналу запитів: access_log друкує шлях і рядок запиту — чужі рядки."""
    return uvicorn.Config(create_app(), host=host, port=port, access_log=False, log_level=log_level)


def _serve() -> int:
    try:
        host, port = _host_port()
    except (config.ConfigRefused, Unservable) as refused:
        print(f"vn serve: {refused}", file=sys.stderr)
        return 2
    uvicorn.Server(_uvicorn_config(host, port, "info")).run()
    return 0


class _Background:
    """create_app в uvicorn у фоновому потоці на час однієї команди vn."""

    def __init__(self, host: str, port: int) -> None:
        self._server = uvicorn.Server(_uvicorn_config(host, port, "warning"))
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def __enter__(self) -> Self:
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                raise Unservable("фоновий сервер не піднявся")
            time.sleep(0.05)
        return self

    def __exit__(self, *_: object) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)


def _call(profile: str, method: str, path: str, params: list[str], find: str | None) -> int:
    """Друкує код, Location, Content-Type і тіло JSON; з HTML — лише «знайдено» чи «немає» за --find."""
    if not method.isascii() or not method.isalpha() or not method.isupper():
        print("vn call: МЕТОД — великі латинські літери", file=sys.stderr)
        return 2
    if not path.startswith("/"):
        print("vn call: ШЛЯХ починається з /", file=sys.stderr)
        return 2
    fields: list[tuple[str, str]] = []
    for param in params:
        name, sep, value = param.partition("=")
        if not sep or not name:
            print("vn call: --param має вигляд k=v", file=sys.stderr)
            return 2
        fields.append((name, value))
    response = _reach(profile, "vn call", lambda base_url: _request(base_url, method, path, fields))
    if isinstance(response, int):
        return response
    print(f"код: {response.status_code}")
    print(f"Location: {response.headers.get('location', 'немає')}")
    content_type = response.headers.get("content-type", "")
    print(f"Content-Type: {content_type or 'немає'}")
    if content_type.split(";")[0].strip() == "application/json":
        print(f"тіло: {response.text}")
    if find is not None:
        seen = find.encode("utf-8")
        headers = b"\n".join(name + b": " + value for name, value in response.headers.raw)
        print(f"{find}: {'знайдено' if seen in headers or seen in response.content else 'немає'}")
    return 0


def _request(base_url: str, method: str, path: str, fields: list[tuple[str, str]]) -> httpx.Response:
    """Запит без переходів: для POST поля йдуть у форму, для решти — у рядок запиту."""
    with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
        if method == "POST":
            return client.request(method, path, data=dict(fields))
        return client.request(method, path, params=tuple(fields))


def _reach[T](profile: str, command: str, send: Callable[[str], T]) -> T | int:
    """Що повернув send(BASE_URL); на local, коли адреса мовчить, — те саме з фоновим create_app. Інакше код виходу."""
    try:
        base_url = config.load().base_url
        if not base_url:
            raise Unservable("BASE_URL порожній")
        try:
            return send(base_url)
        except httpx.ConnectError:
            if profile != "local":
                print(f"{command}: адреса мовчить", file=sys.stderr)
                return 1
            with _Background(*_host_port()):
                return send(base_url)
    except (config.ConfigRefused, Unservable) as refused:
        print(f"{command}: {refused}", file=sys.stderr)
        return 2


class AgentMissing(Exception):
    """Немає token програми для --as."""


def _mcp(profile: str, first: str, payload: str | None, method: str | None, agent: str | None) -> int:
    """POST /mcp з одним запитом JSON-RPC; друкує код HTTP, WWW-Authenticate і тіло JSON."""
    if method is None:
        if payload is None:
            print("vn mcp: потрібні TOOL і 'JSON'", file=sys.stderr)
            return 2
        tool, text = first, payload
    else:
        if payload is not None:
            print("vn mcp: з --method — лише 'JSON'", file=sys.stderr)
            return 2
        tool, text = None, first
    try:
        value = json.loads(text)
    except ValueError:
        print("vn mcp: JSON не розбирається", file=sys.stderr)
        return 2
    if not isinstance(value, dict):
        print("vn mcp: JSON — не об'єкт", file=sys.stderr)
        return 2
    rpc_method = method if method is not None else "tools/call"
    params: object = value if tool is None else {"name": tool, "arguments": value}
    message: dict[str, object] = {"jsonrpc": "2.0", "method": rpc_method, "params": params}
    if not rpc_method.startswith("notifications/"):
        message["id"] = 1
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    if rpc_method != "initialize":
        headers["MCP-Protocol-Version"] = MCP_VERSION
    if agent is not None:
        try:
            headers["Authorization"] = f"Bearer {_agent_token(profile, agent)}"
        except AgentMissing as missing:
            print(f"vn mcp: {missing}", file=sys.stderr)
            return 2
    body = json.dumps(message).encode("utf-8")

    def send(base_url: str) -> httpx.Response:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
            return client.post("/mcp", content=body, headers=headers)

    response = _reach(profile, "vn mcp", send)
    if isinstance(response, int):
        return response
    print(f"код: {response.status_code}")
    print(f"WWW-Authenticate: {response.headers.get('www-authenticate', 'немає')}")
    content_type = response.headers.get("content-type", "")
    if content_type.split(";")[0].strip() == "application/json":
        print(f"тіло: {response.text}")
    else:
        print(f"тіло: {'немає' if not response.content else 'не JSON'}")
    return 0


def _agent_path(profile: str, name: str) -> Path:
    """.cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json; ім'я не [a-z0-9_-] до 64 знаків — AgentMissing."""
    if _AGENT_NAME.fullmatch(name) is None:
        raise AgentMissing("ІМ'Я — [a-z0-9_-], до 64 знаків")
    return ROOT / ".cache" / "vn" / profile / "agents" / f"{name}.json"


def _registration(name: str, redirect: str) -> dict[str, object]:
    """Тіло POST /register для програми ІМ'Я з однією адресою повернення."""
    return {
        "client_name": name,
        "redirect_uris": [redirect],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }


def _registered(command: str, profile: str, name: str, redirect: str, response: httpx.Response) -> str | int:
    """Друкує код і тіло реєстрації; на 201 пише client_id і адресу у файл програми й повертає client_id.

    Не 201 — 0, не JSON чи без client_id — 1 (код виходу). Файл програми пишеться наново: нова реєстрація —
    нова програма, token старої до неї не пасує.
    """
    print(f"код: {response.status_code}")
    content_type = response.headers.get("content-type", "")
    if content_type.split(";")[0].strip() != "application/json":
        print(f"тіло: {'немає' if not response.content else 'не JSON'}")
        return 1
    print(f"тіло: {response.text}")
    if response.status_code != 201:
        return 0
    body = response.json()
    client_id = body.get("client_id") if isinstance(body, dict) else None
    if not isinstance(client_id, str) or not client_id.startswith("k-"):
        print(f"{command}: у відповіді немає client_id", file=sys.stderr)
        return 1
    path = _agent_path(profile, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"client_id": client_id, "redirect_uri": redirect}) + "\n", encoding="utf-8")
    print(f"збережено: .cache/vn/{profile}/agents/{name}.json")
    return client_id


def _oauth_register(profile: str, name: str, redirect: str) -> int:
    """POST /register як програма agent ІМ'Я; друкує код і тіло. На 201 — client_id і адресу у файл програми."""
    try:
        _agent_path(profile, name)
    except AgentMissing as missing:
        print(f"vn oauth register: {missing}", file=sys.stderr)
        return 2

    def send(base_url: str) -> httpx.Response:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
            return client.post("/register", json=_registration(name, redirect))

    response = _reach(profile, "vn oauth register", send)
    if isinstance(response, int):
        return response
    done = _registered("vn oauth register", profile, name, redirect, response)
    return done if isinstance(done, int) else 0


@dataclass(frozen=True)
class _Ceremony:
    """Кроки passkey після сторінки входу: відповіді сервера й те, що зробив програмний passkey."""

    options: httpx.Response | None
    made: passkey.Made | None = None
    rp_id: str = ""
    created: httpx.Response | None = None
    refused: str = ""


def _ceremony(client: httpx.Client, base_url: str, page: str, bad_origin: bool) -> _Ceremony:
    """options → програмний passkey → POST /passkey/new (без переходу за Location)."""
    found = _FLOW_FIELD.search(page)
    if found is None:
        return _Ceremony(None, refused="на сторінці немає поля flow")
    flow = found.group(1)
    options = client.post("/passkey/new/options", data={"flow": flow})
    given = options.json() if options.status_code == 200 else None
    if not isinstance(given, dict) or not isinstance(given.get("ceremony"), str):
        return _Ceremony(options, refused="у відповіді немає параметрів")
    try:
        made = passkey.create(given.get("options"), BAD_ORIGIN if bad_origin else base_url)
    except passkey.PasskeyRefused as refused:
        return _Ceremony(options, refused=str(refused))
    rp = given["options"]["rp"]["id"]
    created = client.post(
        "/passkey/new", data={"flow": flow, "ceremony": given["ceremony"], "credential": json.dumps(made.credential)}
    )
    return _Ceremony(options, made, rp, created)


def _showcase_exists(showcase: str) -> str:
    """Чи є вітрина в базі: «створено», «не створено» чи чому не видно (без тексту psycopg)."""
    try:
        with db.connect() as conn:
            row = conn.execute("SELECT count(*) FROM showcase WHERE id = %s", (showcase,)).fetchone()
    except (config.ConfigRefused, db.DatabaseUnreachable, psycopg.Error) as error:
        return f"не перевірено ({type(error).__name__})"
    return "створено" if row is not None and row[0] else "не створено"


def _print_ceremony(profile: str, name: str, state: str, steps: _Ceremony, bad_origin: bool) -> int:
    """Друкує кроки passkey: коди, номер a-…, «код отримано» (сам код — ні); ключ — у файл, коли сервер прийняв."""
    print("passkey:")
    if steps.options is not None:
        print(f"options: код {steps.options.status_code}")
    if steps.made is None or steps.created is None:
        print(f"vn login new: {steps.refused}", file=sys.stderr)
        return 1
    print(f"вітрина: {steps.made.showcase}")
    print(f"origin у clientData: {BAD_ORIGIN if bad_origin else 'BASE_URL'}")
    created = steps.created
    print(f"/passkey/new: код {created.status_code}")
    if created.status_code != 303:
        print(f"rejection: {'знайдено' if b'rejection' in created.content else 'немає'}")
        print(f"вітрину {steps.made.showcase}: {_showcase_exists(steps.made.showcase)}")
        return 0 if bad_origin and created.status_code == 400 else 1
    location = created.headers.get("location", "")
    base, _, query = location.partition("?")
    fields = parse_qs(query, keep_blank_values=True)
    codes, states = fields.get("code", []), fields.get("state", [])
    print(f"адреса програми: {'та сама' if base == DEFAULT_REDIRECT else 'інша'}")
    got = len(codes) == 1 and _CODE.fullmatch(codes[0]) is not None
    print("код отримано" if got else "коду немає")
    print(f"state: {'збігся' if states == [state] else 'не збігся'}")
    print(f"вітрину {steps.made.showcase}: {_showcase_exists(steps.made.showcase)}")
    path = ROOT / ".cache" / "vn" / profile / "passkeys" / f"{name}.json"
    passkey.save(path, steps.made, steps.rp_id)
    print(f"збережено: .cache/vn/{profile}/passkeys/{name}.json")
    return 0 if got and states == [state] and base == DEFAULT_REDIRECT and not bad_origin else 1


def _login_new(profile: str, name: str, pkce: str, redirect: str | None, until: str, bad_origin: bool) -> int:
    """Реєстрація як vn oauth register, далі GET /authorize з PKCE і state: код, Location і слова сторінок.

    PKCE: verifier — 32 випадкові байти base64url; S256 — challenge sha256 від нього, plain — він сам.
    `--redirect` — адреса в запиті authorize, інша за зареєстровану. Слова — кожен рядок `pages/words.py`:
    «знайдено» чи «немає» в тілі відповіді. `--until code` — далі options, програмний passkey
    (`ops/passkey.py`) і `POST /passkey/new`: номер a-… і «код отримано»; `--bad-origin` — clientData з чужим
    origin, успіх — відмова `rejection` і вітрини немає.
    """
    command = "vn login new"
    try:
        _agent_path(profile, name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    if bad_origin and until != "code":
        print(f"{command}: --bad-origin — лише з --until code", file=sys.stderr)
        return 2
    verifier = random.token_urlsafe(32)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        if pkce == "S256"
        else verifier
    )
    state = random.token_urlsafe(16)

    def send(base_url: str) -> tuple[httpx.Response, httpx.Response | None, _Ceremony | None]:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
            registration = client.post("/register", json=_registration(name, DEFAULT_REDIRECT))
            body = registration.json() if registration.status_code == 201 else None
            client_id = body.get("client_id") if isinstance(body, dict) else None
            if not isinstance(client_id, str):
                return registration, None, None
            params = {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": redirect or DEFAULT_REDIRECT,
                "code_challenge": challenge,
                "code_challenge_method": pkce,
                "resource": base_url + "/mcp",
                "state": state,
            }
            page = client.get("/authorize", params=params)
            if until != "code" or page.status_code != 200:
                return registration, page, None
            return registration, page, _ceremony(client, base_url, page.text, bad_origin)

    answers = _reach(profile, command, send)
    if isinstance(answers, int):
        return answers
    registration, page, steps = answers
    print("реєстрація:")
    done = _registered(command, profile, name, DEFAULT_REDIRECT, registration)
    if isinstance(done, int):
        return done or 1
    if page is None:
        return 1
    print("authorize:")
    print(f"код: {page.status_code}")
    print(f"Location: {page.headers.get('location', 'немає')}")
    print(f"Content-Type: {page.headers.get('content-type', 'немає')}")
    print(f"Content-Security-Policy: {page.headers.get('content-security-policy', 'немає')}")
    text = page.text
    for word in WORDS.values():
        print(f"{word}: {'знайдено' if word in text else 'немає'}")
    if until != "code":
        return 0
    if steps is None:
        print(f"{command}: сторінки входу немає", file=sys.stderr)
        return 1
    return _print_ceremony(profile, name, state, steps, bad_origin)


def _agent_token(profile: str, name: str) -> str:
    """Token програми з .cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json (поле token; файл створить vn login, картка 12)."""
    path = _agent_path(profile, name)
    if not path.is_file():
        raise AgentMissing(f"немає .cache/vn/{profile}/agents/{name}.json")
    try:
        token = json.loads(path.read_text(encoding="utf-8")).get("token")
    except (ValueError, AttributeError):
        token = None
    if not isinstance(token, str) or not token:
        raise AgentMissing(f"у .cache/vn/{profile}/agents/{name}.json немає token")
    return token
