"""`vn` — команда оператора. Профіль `--at local|dev|prod` (до чи після підкоманди): [env] з deploy/ПРОФІЛЬ.toml (local — поверх dev) і .env з кореня йдуть у змінні середовища, [ops] ops_account — у IMPERSONATE_SA, [ops] service — назва сервісу Cloud Run (Cloud Logging для canary)."""

import argparse
import base64
import hashlib
import html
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

from ops import (
    agents,
    armor,
    canary,
    cimd,
    console,
    lang,
    passkey,
    probe,
    ready,
    registry,
    replay,
    site,
    smoke,
    upload,
    vocab,
    wipe,
)
from ops import page as page_ops
from vitryny.base import config, ids
from vitryny.cards import remove as card_remove
from vitryny.human import storage
from vitryny.human.member import Unreadable, member_text
from vitryny.human.put import PURPOSES, Put, put_text
from vitryny.human.put import WORDS as PURPOSE_WORDS
from vitryny.human.put import object_name as put_object_name
from vitryny.jobs import night
from vitryny.log.append import AppendRefused, append
from vitryny.log.types import EventType
from vitryny.log.verify import verify
from vitryny.out.encode import encode
from vitryny.out.errors import ErrorCode, Refusal
from vitryny.out.texts import TEXTS
from vitryny.out.values import Code, Id, Num
from vitryny.pages.login import shown_name
from vitryny.pages.words import WORDS
from vitryny.rep import trust
from vitryny.retrieval import client as retrieval_client
from vitryny.retrieval import collections as retrieval_collections
from vitryny.retrieval.embed import embed
from vitryny.settings.start import ARMOR_MAX_CHARS, SEARCH_FLOOR, TOPICS
from vitryny.store import db, migrate
from vitryny.vocab import DATA as VOCAB_DATA
from vitryny.vocab import version as vocab_version
from vitryny.web.app import create_app
from vitryny.workshop import decide
from vitryny.workshop import remove as idea_remove
from vitryny.workshop.topics import seed as seed_topics

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ("local", "dev", "prod")
MCP_VERSION = "2026-07-28"
DEFAULT_REDIRECT = "http://127.0.0.1:8766/cb"
SIGNING_KEY_BYTES = 32
_AGENT_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_FLOW_FIELD = re.compile(r'name="flow" value="([A-Za-z0-9_.-]+)"')
_PAGE_CODE = re.compile(r'<main data-code="([a-z_]+)">')
_PLACE = re.compile(r"\{[a-z_]+\}")
# Слова попередніх чернеток, яких на сторінці входу вже не має бути (картки 10a, 10b і 10c — українські слова).
_GONE = (
    "Ім'я та пошта не потрібні.",
    "Створити вітрину",
    "У мене вже є вітрина",
    "у звичайному браузері",
    "вибери телефон",
    "Мережа вітрин",
    "Створити ключ доступу",
    "Showcase Network",
)
# Хост на сторінці входу — жирним (pages/login.py: _host); тега через board try не передати, тож vn шукає сам:
# «App address: <strong>» — шматок `login.address` до `{host}`, як його екранує `pages/frame.py: word`.
_BOLD_HOST = html.escape(WORDS["login.address"].split("{host}")[0], quote=False) + "<strong>"
# Тег noindex, як його ставить `pages/frame.py: document` (`out/texts.py`, `http.robots.noindex`).
_META_NOINDEX = f'<meta name="robots" content="{TEXTS["http.robots.noindex"]}">'
_CODE = re.compile(r"[A-Za-z0-9_-]{43}")
BAD_ORIGIN = "https://zq7mark.invalid"
_SECRET = re.compile(r"[A-Za-z0-9_-]{43}")
BACKDATE_DAYS_HI = 3650
REMOVE_REASONS = card_remove.REASONS  # причини зняття оператором (картка 69)


def main() -> None:
    parser = argparse.ArgumentParser(prog="vn", description="Команда оператора мережі вітрин.")
    parser.add_argument("--at", choices=PROFILES, default="local", help="профіль: local (типово), dev чи prod (домен)")
    at = argparse.ArgumentParser(add_help=False)
    at.add_argument(
        "--at", choices=PROFILES, default=argparse.SUPPRESS, help="профіль: local (типово), dev чи prod (домен)"
    )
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
    call = commands.add_parser("call", parents=[at], help="запит до сервера: код, Location, Content-Type, X-Robots-Tag, тіло JSON чи text/plain")
    call.add_argument("method", metavar="МЕТОД", help="GET, POST, …")
    call.add_argument("path", metavar="ШЛЯХ", help="шлях від BASE_URL, з /")
    call.add_argument("--param", action="append", default=[], metavar="k=v", help="GET — рядок запиту, POST — форма")
    call.add_argument("--find", metavar="РЯДОК", help="чи є рядок у відповіді: «знайдено» чи «немає»")
    call.add_argument(
        "--before",
        nargs=2,
        action="append",
        default=[],
        metavar=("РЯДОК1", "РЯДОК2"),
        help="чи перше входження РЯДОК1 у тілі стоїть перед першим РЯДОК2: «раніше», «пізніше» чи «немає»",
    )
    call.add_argument(
        "--page", metavar="ІМ'Я", help="cookie сесії з .cache/vn/ПРОФІЛЬ/pages/ІМ'Я.json (vn page signin)"
    )
    page = commands.add_parser("page", help="сторінки під ключем для людей: signin, off, chat, delete")
    page_commands = page.add_subparsers(dest="page_command", required=True)
    page_signin = page_commands.add_parser(
        "signin",
        parents=[at],
        help="GET /signin і POST /signin програмним passkey з .cache/vn/ПРОФІЛЬ/passkeys/: код, Location, назва й"
        " ознаки cookie (без значення); cookie — у .cache/vn/ПРОФІЛЬ/pages/ІМ'Я.json (600)",
    )
    page_signin.add_argument("--passkey", required=True, metavar="ІМ'Я", help="passkey з vn login new")
    page_signin.add_argument("--next", default="/agents", metavar="ШЛЯХ", help="куди повернутися (типово /agents)")
    page_off = page_commands.add_parser(
        "off",
        parents=[at],
        help="GET /agents під сесією ІМ'Я (vn page signin), форма «Disconnect» програми k-… і POST /agents/off:"
        " коди, Location і код сторінки",
    )
    page_off.add_argument("--page", required=True, metavar="ІМ'Я", help="сесія з .cache/vn/ПРОФІЛЬ/pages/ІМ'Я.json")
    page_off.add_argument("--client", required=True, metavar="k-НОМЕР", help="програма, яку вимкнути")
    page_chat = page_commands.add_parser(
        "chat",
        parents=[at],
        help="GET /chat/r-… під сесією ІМ'Я (vn page signin), форма чату і POST /chat/r-…: коди, «збережено» чи код"
        " відмови, вердикт Model Armor і скільки повідомлень до й після; тексту не друкує",
    )
    page_chat.add_argument("--page", required=True, metavar="ІМ'Я", help="сесія з .cache/vn/ПРОФІЛЬ/pages/ІМ'Я.json")
    page_chat.add_argument("request", metavar="r-НОМЕР", help="запит accepted, у чаті якого писати")
    page_chat.add_argument("text", nargs="?", metavar="ТЕКСТ", help="текст повідомлення")
    page_chat.add_argument(
        "--probe", type=int, metavar="N", help="текст — приклад N з ops/probes/armor_uk.toml (замість ТЕКСТ)"
    )
    page_delete = page_commands.add_parser(
        "delete",
        parents=[at],
        help="GET /showcase/delete під сесією ІМ'Я (vn page signin), свіжий підпис програмним passkey ІМ'Я і POST"
        " /showcase/delete: коди, підсумок, скільки чого стерто; перевіряє, що в бакетах і колекціях її об'єктів 0",
    )
    page_delete.add_argument("--page", required=True, metavar="ІМ'Я", help="сесія й passkey ІМ'Я (vn page signin)")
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
    login = commands.add_parser(
        "login", help="вхід програми agent: new (нова вітрина), existing (вітрина вже є), refresh чи key (код для Muse)"
    )
    login_commands = login.add_subparsers(dest="login_command", required=True)
    login_new = login_commands.add_parser(
        "new",
        parents=[at],
        help="реєстрація (як oauth register), PKCE і GET /authorize: код, Location, «знайдено» чи «немає» для слів сторінок;"
        " далі програмний passkey (номер a-…, «код отримано») і POST /token: «token отримано»; --until зупиняє раніше",
    )
    login_new.add_argument("--name", required=True, metavar="ІМ'Я", help="ім'я програми: [a-z0-9_-], до 64 знаків")
    login_new.add_argument(
        "--until",
        choices=("page", "code"),
        help="де зупинитися: page — сторінка входу, code — passkey і одноразовий код (типово — до token)",
    )
    login_new.add_argument(
        "--bad-verifier",
        action="store_true",
        help="без --until: у POST /token чужий code_verifier (успіх — invalid_grant)",
    )
    login_new.add_argument(
        "--resource", metavar="АДРЕСА", help="без --until: інший resource лише в POST /token (успіх — invalid_target)"
    )
    login_existing = login_commands.add_parser(
        "existing",
        parents=[at],
        help="реєстрація нової програми, GET /authorize, вхід програмним passkey з .cache/vn/ПРОФІЛЬ/passkeys/"
        " («Sign in with a passkey»): спершу «ключ відомий», далі номер a-…, sign_count до і після, iss,"
        " «token отримано»",
    )
    login_existing.add_argument("--name", required=True, metavar="ІМ'Я", help="ім'я нової програми: [a-z0-9_-]")
    login_existing.add_argument(
        "--passkey",
        required=True,
        metavar="ІМ'Я_PASSKEY",
        help="passkey з vn login new; незнайомий vn створює сам, не реєструючи (успіх — «ключ відомий: ні» і"
        " сторінка rejection)",
    )
    login_key = login_commands.add_parser(
        "key",
        parents=[at],
        help="код для Muse: GET /connect, програмний passkey (новий — нова вітрина; --passkey — наявний) і сторінка"
        " коду; друкує коди, Cache-Control, слова сторінок, a-…, k-… і «ключ отримано» (самого ключа — ні); ключ —"
        " у .cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json (600)",
    )
    login_key.add_argument("--name", required=True, metavar="ІМ'Я", help="ім'я програми: [a-z0-9_-], до 64 знаків")
    login_key.add_argument(
        "--passkey", metavar="ІМ'Я_PASSKEY", help="passkey з vn login new (типово — новий passkey ІМ'Я і нова вітрина)"
    )
    login_refresh = login_commands.add_parser(
        "refresh",
        parents=[at],
        help="POST /token з refresh token програми: нова пара в .cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json",
    )
    login_refresh.add_argument("--as", dest="agent", required=True, metavar="ІМ'Я", help="програма з vn login new")
    login_refresh.add_argument(
        "--old", action="store_true", help="ще раз попереднім refresh token (успіх — invalid_grant)"
    )
    login_new.add_argument(
        "--bad-origin", action="store_true", help=f"з --until code: clientData з чужим origin ({BAD_ORIGIN})"
    )
    login_new.add_argument("--pkce", choices=("S256", "plain"), default="S256", help="метод PKCE (типово S256)")
    login_new.add_argument(
        "--client",
        choices=("dcr", "cimd"),
        default="dcr",
        help="як програма представляється: dcr — POST /register (типово), cimd — адреса свого документа"
        f" (vn віддає його сам на http://{cimd.HOST}:ПОРТ/ІМ'Я.json)",
    )
    login_new.add_argument(
        "--mismatch",
        action="store_true",
        help="з --client cimd: у документі інший client_id (успіх — сторінка invalid_client без переходу)",
    )
    login_new.add_argument(
        "--redirect", metavar="АДРЕСА", help=f"адреса в запиті authorize, інша за зареєстровану ({DEFAULT_REDIRECT})"
    )
    login_new.add_argument(
        "--display", metavar="ТЕКСТ", help="client_name програми (типово — ІМ'Я): як назва стане на сторінці"
    )
    database = commands.add_parser("db", help="база: status чи migrate")
    database_commands = database.add_subparsers(dest="db_command", required=True)
    database_commands.add_parser(
        "status", parents=[at], help="версія PostgreSQL, база, ХОСТ:ПОРТ/БАЗА, застосовані, нові, змінені й попереду міграції"
    )
    database_commands.add_parser(
        "migrate",
        parents=[at],
        help="застосувати нові міграції: номери або «нового немає» (і «попереду: …», коли є); від 0002 — подія ops.migrated;"
        " далі засіяти теми з settings/start.py (скільки тем) і завантажити словник"
        " з src/vitryny/vocab/data, як vn vocab load",
    )
    words = commands.add_parser("vocab", help="словник: load, show чи build")
    words_commands = words.add_subparsers(dest="vocab_command", required=True)
    words_load = words_commands.add_parser(
        "load",
        parents=[at],
        help="коди з *.toml у таблицю code: версія словника і скільки кодів нових, змінених, без змін;"
        " код із бази, якого немає у файлах, — відмова, нічого не записано",
    )
    words_load.add_argument(
        "--from",
        dest="folder",
        type=Path,
        default=None,
        metavar="ТЕКА",
        help="тека з *.toml (типово src/vitryny/vocab/data)",
    )
    words_show = words_commands.add_parser(
        "show", parents=[at], help="коди групи: код, назва, фраза, версія; спершу версія словника"
    )
    words_show.add_argument("group", metavar="ГРУПА", help="група словника: interests, manners, times, …")
    words_build = words_commands.add_parser(
        "build",
        parents=[at],
        help="записати src/vitryny/vocab/data/langs.toml і countries.toml: коди з pycountry, назви з babel (CLDR);"
        " друкує версії джерел і скільки кодів; далі vn vocab load",
    )
    words_build.add_argument(
        "lists", nargs="+", choices=sorted(vocab.BUILDS), metavar="ПЕРЕЛІК", help="langs, countries"
    )
    log = commands.add_parser("log", help="журнал подій: tail, verify чи replay")
    log_commands = log.add_subparsers(dest="log_command", required=True)
    tail = log_commands.add_parser(
        "tail", parents=[at], help="останні рядки журналу: seq, at, type, showcase, refs, codes, nums, prev, hash"
    )
    tail.add_argument("count", nargs="?", type=_positive, default=20, metavar="N", help="скільки рядків (типово 20)")
    log_commands.add_parser(
        "verify", parents=[at], help="ланцюжок hash цілий чи перший зламаний seq; чи відкидає база UPDATE журналу"
    )
    log_commands.add_parser(
        "replay",
        parents=[at],
        help="відтворити вітрини, програми, пари, словник, слова людей, історичні налаштування, підписки, ідеї, картки й"
        " запити на знайомство з журналу"
        " й звірити з таблицями:"
        " «збіг» чи розбіжності, код 1",
    )
    commands.add_parser(
        "lang",
        parents=[at],
        help="кирилиця в тому, що сервер віддає людям і agents: WORDS, TEXTS, vocab/data, static поза коментарями,"
        " <html lang=\"en\">, назви тем, label у таблицях code і topic;"
        " «кирилиці немає» чи файл, ключ і рядок — код 1",
    )
    commands.add_parser(
        "smoke",
        parents=[at],
        help="увесь вхід agent на сервері профілю, по рядку на крок: about, initialize, метадані, /register, passkey,"
        " /token, me, refresh, me; програма й passkey — smoke-… у .cache/vn/ПРОФІЛЬ/; розбіжність — код 1",
    )
    commands.add_parser(
        "agents",
        parents=[at],
        help="програми з token на BASE_URL профілю + /mcp: k-…, вид, вітрини a-…, останній візит, викликів;"
        " «vn» — програми з .cache/vn/ПРОФІЛЬ/agents/ і canary-clients; назв не друкує",
    )
    canary_command = commands.add_parser(
        "canary",
        parents=[at],
        help="мітки в усіх полях входу; пошук у відповідях, журналі й виводі сервера; знахідка — код 1",
    )
    canary_command.add_argument(
        "--no-exceptions", action="store_true", help="зняти винятки Echo (id, redirect_uris, state, адреса в Location)"
    )
    probe_command = commands.add_parser("probe", help="перевірочні вітрини (картка 42): existing")
    probe_commands = probe_command.add_subparsers(dest="probe_command", required=True)
    probe_commands.add_parser(
        "existing",
        parents=[at],
        help="позначити probe наявні вітрини, які створив vn (ознаки — ops/probe.py); друкує, скільки за якою ознакою",
    )
    armor_command = commands.add_parser("armor", help="Model Armor (замок 2): text чи probe; текстів не друкує")
    armor_commands = armor_command.add_subparsers(dest="armor_command", required=True)
    armor_text = armor_commands.add_parser(
        "text", parents=[at], help="вердикт на один текст: «пройшло» чи «не пройшло» і коди фільтрів"
    )
    armor_text.add_argument("text", metavar="ТЕКСТ", help="текст, як його надіслав би учасник")
    armor_commands.add_parser(
        "probe",
        parents=[at],
        help="набір ops/probes/armor_uk.toml справжнім Model Armor: номер, мова, вид, спіймано чи ні;"
        " по мовах — частка спійманих атак, хибних тривог і скільки skipped",
    )
    human = commands.add_parser("human", help="слова людини (замки 2 і 3): put; самого тексту не друкує")
    human_commands = human.add_subparsers(dest="human_command", required=True)
    human_put = human_commands.add_parser(
        "put",
        parents=[at],
        help="слова від вітрини з token програми ІМ'Я: межа, простий текст, мова, карантин, Model Armor, оригінали;"
        " друкує призначення, межу, h-, стан, коди вердикту, «є» чи «немає» об'єкта в кожному бакеті і чи"
        " складається member_text",
    )
    human_put.add_argument("--as", dest="agent", required=True, metavar="ІМ'Я", help="програма з vn login new")
    human_put.add_argument("--lang", metavar="КОД", help="мова тексту — код групи langs (для words — не потрібна)")
    human_put.add_argument(
        "--purpose",
        choices=(*PURPOSES, PURPOSE_WORDS),
        default="card",
        help="призначення; межа одна — ARMOR_MAX_CHARS з settings/start.py (Model Armor); без нього — card",
    )
    human_text = human_put.add_mutually_exclusive_group(required=True)
    human_text.add_argument("text", nargs="?", metavar="ТЕКСТ", help="слова, як їх написала б людина")
    human_text.add_argument("--chars", type=_positive, metavar="N", help="слова з N літер, складені самим vn")
    human_text.add_argument("--sample", choices=("html",), help="html — текст з розміткою, складений самим vn")
    upload_command = commands.add_parser(
        "upload",
        parents=[at],
        help="малюнок картки (картка 44): upload_link і PUT (--as) чи форма сторінки /v/… (--page); коди, підсумок,"
        " h- з події upload.used, карантин і оригінал",
    )
    upload_who = upload_command.add_mutually_exclusive_group(required=True)
    upload_who.add_argument("--as", dest="agent", metavar="ІМ'Я", help="програма з vn login new: upload_link і PUT")
    upload_who.add_argument(
        "--page", metavar="ІМ'Я", help="програма й сесія ІМ'Я (vn page signin --passkey ІМ'Я): view_link і форма /v/…"
    )
    upload_command.add_argument("card", metavar="КАРТКА", help="номер своєї картки c-…")
    upload_command.add_argument("--sample", required=True, choices=upload.SAMPLES, help="який файл скласти")
    upload_command.add_argument("--again", action="store_true", help="другий PUT на ту саму адресу (лише з --as)")
    retrieval = commands.add_parser("retrieval", help="колекції Agent Retrieval: status, show, query")
    retrieval_commands = retrieval.add_subparsers(dest="retrieval_command", required=True)
    retrieval_commands.add_parser(
        "status", parents=[at], help="скільки об'єктів у кожній із шести колекцій; збій Google — код 1"
    )
    retrieval_show = retrieval_commands.add_parser(
        "show",
        parents=[at],
        help="об'єкт картки c-НОМЕР у колекціях видів: колекція, вид, мови, країна, стан, перші 80 знаків text;"
        " без вектора; немає ніде — код 1",
    )
    retrieval_show.add_argument("card", metavar="c-НОМЕР", help="номер картки")
    retrieval_query = retrieval_commands.add_parser(
        "query",
        parents=[at],
        help="запит до колекції виду: за змістом (--like), за словами (--text) чи гібрид (обидва); стан active;"
        " друкує номер і схожість за змістом",
    )
    retrieval_query.add_argument("kind", choices=retrieval_client.KINDS, metavar="ВИД", help="вид колекції")
    retrieval_query.add_argument("--like", metavar="ТЕКСТ", help="текст, з якого рахується вектор запиту")
    retrieval_query.add_argument("--text", metavar="ТЕКСТ", help="слова для пошуку за полем text")
    retrieval_query.add_argument(
        "--words", type=int, default=50, metavar="0–100", help="вага слів у гібриді (типово 50 — порівну)"
    )
    retrieval_query.add_argument(
        "--floor",
        type=int,
        default=SEARCH_FLOOR,
        metavar="N",
        help=f"поріг схожості за змістом (типово {SEARCH_FLOOR})",
    )
    site_command = commands.add_parser(
        "site", help="відкритий сайт (картка 65): build, show, path, get, console, indexnow"
    )
    site_commands = site_command.add_subparsers(dest="site_command", required=True)
    site_build = site_commands.add_parser(
        "build",
        parents=[at],
        help="будівник сайту: стан, курсор, числа, з --list шляхи; без --dry — лише --at dev (інакше код 2)",
    )
    site_build.add_argument("--dry", action="store_true", help="лише скласти й показати: без Hosting і запису")
    site_build.add_argument("--full", action="store_true", help="увесь сайт, а не лише змінене")
    site_build.add_argument("--list", dest="listed", action="store_true", help="шляхи і що з кожним")
    site_show = site_commands.add_parser(
        "show",
        parents=[at],
        help="файл, як склав би будівник зараз: є чи немає, розмір, правило, robots; тексту не друкує",
    )
    site_show.add_argument(
        "path",
        metavar="ШЛЯХ",
        help="/p/c-НОМЕР, сторінка виду (/interests, …), /404, /site.css, /robots.txt, /sitemap.xml чи /llms.txt",
    )
    site_show.add_argument("--find", metavar="Р", help="чи є рядок у файлі: «знайдено» чи «немає»")
    site_path = site_commands.add_parser(
        "path", parents=[at], help="шлях сторінки картки, чи вона в pub і чи викладена"
    )
    site_path.add_argument("card", metavar="c-НОМЕР", help="номер картки")
    site_get = site_commands.add_parser(
        "get", parents=[at], help="GET SITE_URL+ШЛЯХ без переходів: код і заголовки; тексту не друкує"
    )
    site_get.add_argument("path", metavar="ШЛЯХ", help="шлях від SITE_URL, з /")
    site_get.add_argument("--find", metavar="Р", help="чи є рядок у тілі: «знайдено» чи «немає»")
    site_get.add_argument("--expect", type=int, metavar="КОД", help="очікуваний код")
    site_get.add_argument("--wait", type=int, default=0, metavar="С", help="скільки секунд чекати --expect")
    site_console = site_commands.add_parser(
        "console", help="Google Search Console для домену SITE_URL (картка 70): token, verify, status; як vitryny-ops"
    )
    console_commands = site_console.add_subparsers(dest="console_command", required=True)
    console_commands.add_parser("token", parents=[at], help="значення запису TXT, яким Google підтверджує домен")
    console_commands.add_parser(
        "verify",
        parents=[at],
        help="підтвердити домен записом TXT, додати ресурс sc-domain: і sitemap; код кожного; повтор безпечний",
    )
    console_commands.add_parser(
        "status", parents=[at], help="лише читає: рівень доступу до ресурсу й поля sitemap; ресурсу немає — код 1"
    )
    site_indexnow = site_commands.add_parser(
        "indexnow", parents=[at], help="адреси з живого sitemap до IndexNow: скільки адрес і код (картка 70)"
    )
    site_indexnow.add_argument(
        "--dry", action="store_true", help="лише чи сайт віддає /КЛЮЧ.txt з ключем і скільки адрес у sitemap"
    )
    registry_command = commands.add_parser(
        "registry", help="запис MCP server у MCP Registry (картка 71, deploy/registry/server.json): check, show"
    )
    registry_commands = registry_command.add_subparsers(dest="registry_command", required=True)
    registry_commands.add_parser(
        "check",
        parents=[at],
        help="звірити server.json з кодом і профілем (title, description, version, websiteUrl, remotes, name) і"
        " правилами схеми: «збіг» чи кожне поле, код 1",
    )
    registry_commands.add_parser(
        "show",
        parents=[at],
        help="запис name з server.json в офіційному реєстрі (без входу): version, status, isLatest, publishedAt,"
        " remotes; немає — код 1",
    )
    ideas = commands.add_parser("ideas", help="рішення оператора про ідею Майстерні: accept чи decline")
    ideas_commands = ideas.add_subparsers(dest="ideas_command", required=True)
    for decision, what in (("accept", "прийняти"), ("decline", "відхилити")):
        decide_parser = ideas_commands.add_parser(
            decision,
            parents=[at],
            help=f"{what} ідею N: стан ідеї в базі й у колекції Майстерні, подія idea.{decision}ed;"
            " налаштувань не міняє; відмова — код і поле",
        )
        decide_parser.add_argument("number", type=_positive, metavar="N", help="номер ідеї")
    ideas_remove = ideas_commands.add_parser(
        "remove",
        parents=[at],
        help="стерти текст ідеї N (чи аргументу a-НОМЕР на боці --side) з причиною (картка 69, workshop/remove.py):"
        " ідея, голоси й інші аргументи лишаються; події text.erased і text.removed; відмова — код і поле, код 1",
    )
    ideas_remove.add_argument("number", type=_positive, metavar="N", help="номер ідеї")
    ideas_remove.add_argument("--argument", metavar="a-НОМЕР", help="автор аргументу: стерти текст його аргументу")
    ideas_remove.add_argument("--side", choices=("for", "against"), help="сторона аргументу (з --argument)")
    ideas_remove.add_argument("--for", dest="reason", required=True, choices=REMOVE_REASONS, help="причина")
    cards = commands.add_parser("cards", help="картки (картка 69): remove — зняття оператором")
    cards_commands = cards.add_subparsers(dest="cards_command", required=True)
    cards_remove = cards_commands.add_parser(
        "remove",
        parents=[at],
        help="зняти картку c-НОМЕР з причиною (картка 69, cards/remove.py): стан removed і причина, текст стерто;"
        " agent власника бачить їх у me; події text.erased і card.removed; відмова — код і поле, код 1",
    )
    cards_remove.add_argument("card", metavar="c-НОМЕР", help="картка")
    cards_remove.add_argument("--for", dest="reason", required=True, choices=REMOVE_REASONS, help="причина")
    wipe_command = commands.add_parser(
        "wipe",
        parents=[at],
        help="стерти всі дані dev (картка 78, deploy/012): без --yes лише друкує, скільки рядків, об'єктів і файлів"
        " було б стерто",
    )
    wipe_command.add_argument("--yes", action="store_true", help="справді стерти (лише --at dev)")
    commands.add_parser(
        "night",
        parents=[at],
        help="нічна робота (картка 47, jobs/night.py) у транзакції над базою з .env: знімає картки, чий строк минув;"
        " друкує числа",
    )
    rep = commands.add_parser("rep", help="довіра (картка 55): show")
    rep_commands = rep.add_subparsers(dest="rep_command", required=True)
    rep_commands.add_parser(
        "show",
        parents=[at],
        help="довіра з таблиці trust (rep/trust.py) над базою з .env: кожна вітрина active — a- і бал (рядка ще немає —"
        " 0) і час останньої trust.computed",
    )
    local = commands.add_parser("local", help="лише профіль local: backdate")
    local_commands = local.add_subparsers(dest="local_command", required=True)
    backdate = local_commands.add_parser("backdate", help="зсув часу в базі для програм vn: token, showcase, card")
    backdate_commands = backdate.add_subparsers(dest="backdate_command", required=True)
    backdate_token = backdate_commands.add_parser(
        "token",
        parents=[at],
        help="зсунути last_seen token програми vn з .cache/vn/local/agents/ на D днів назад; подія ops.backdated",
    )
    backdate_token.add_argument("--as", dest="agent", required=True, metavar="ІМ'Я", help="програма з vn login new")
    backdate_token.add_argument("--days", required=True, type=_positive, metavar="D", help="на скільки днів назад")
    backdate_showcase = backdate_commands.add_parser(
        "showcase",
        parents=[at],
        help="зсунути created_at вітрини програми vn з .cache/vn/local/agents/ на D днів назад; подія ops.backdated",
    )
    backdate_showcase.add_argument("--as", dest="agent", required=True, metavar="ІМ'Я", help="програма з vn login new")
    backdate_showcase.add_argument("--days", required=True, type=_positive, metavar="D", help="на скільки днів назад")
    backdate_card = backdate_commands.add_parser(
        "card",
        parents=[at],
        help="зсунути created_at і expires_at картки c-НОМЕР вітрини програми vn з .cache/vn/local/agents/ на D днів"
        " назад; чужа — відмова ownership, код 1; подія ops.backdated",
    )
    backdate_card.add_argument("card", metavar="c-НОМЕР", help="картка вітрини програми ІМ'Я")
    backdate_card.add_argument("--as", dest="agent", required=True, metavar="ІМ'Я", help="програма з vn login new")
    backdate_card.add_argument("--days", required=True, type=_positive, metavar="D", help="на скільки днів назад")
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
        sys.exit(_call(args.at, args.method, args.path, args.param, args.find, args.before, args.page))
    if args.command == "page" and args.page_command == "off":
        sys.exit(_page_off(args.at, args.page, args.client))
    if args.command == "page" and args.page_command == "delete":
        sys.exit(_page_delete(args.at, args.page))
    if args.command == "page" and args.page_command == "chat":
        sys.exit(_page_chat(args.at, args.page, args.request, args.text, args.probe))
    if args.command == "page":
        sys.exit(_page_signin(args.at, args.passkey, args.next))
    if args.command == "mcp":
        sys.exit(_mcp(args.at, args.first, args.payload, args.method, args.agent))
    if args.command == "oauth":
        sys.exit(_oauth_register(args.at, args.name, args.redirect))
    if args.command == "login" and args.login_command == "refresh":
        sys.exit(_login_refresh(args.at, args.agent, args.old))
    if args.command == "login" and args.login_command == "key":
        sys.exit(_login_key(args.at, args.name, args.passkey))
    if args.command == "login" and args.login_command == "existing":
        sys.exit(_login_existing(args.at, args.name, args.passkey))
    if args.command == "login":
        sys.exit(
            _login_new(
                args.at,
                args.name,
                args.pkce,
                args.redirect,
                args.until,
                _Bad(args.bad_origin, args.bad_verifier, args.resource, args.mismatch),
                args.client,
                args.display,
            )
        )
    if args.command == "lang":
        sys.exit(_lang())
    if args.command == "smoke":
        sys.exit(_reach(args.at, "vn smoke", lambda base_url: smoke.run(ROOT, args.at, base_url)))
    if args.command == "agents":
        sys.exit(_with_db("vn agents", lambda conn: agents.run(conn, ROOT, args.at, config.load().base_url)))
    if args.command == "canary":
        sys.exit(canary.run(args.at, not args.no_exceptions, _service(args.at)))
    if args.command == "probe":
        sys.exit(_probe_existing())
    if args.command == "armor":
        sys.exit(armor.text(args.text) if args.armor_command == "text" else armor.probe())
    if args.command == "human":
        given = args.text if args.text is not None else _SAMPLE_HTML if args.sample else _letters(args.chars or 0)
        sys.exit(_human_put(args.at, args.agent, given, args.lang, args.purpose))
    if args.command == "local" and args.backdate_command == "showcase":
        sys.exit(_backdate_showcase(args.at, args.agent, args.days))
    if args.command == "local" and args.backdate_command == "card":
        sys.exit(_backdate_card(args.at, args.card, args.agent, args.days))
    if args.command == "night":
        sys.exit(_night())
    if args.command == "wipe":
        sys.exit(wipe.run(args.at, args.yes))
    if args.command == "rep":
        sys.exit(_rep_show())
    if args.command == "upload":
        sys.exit(_upload(args.at, args.agent, args.page, args.card, args.sample, args.again))
    if args.command == "retrieval" and args.retrieval_command == "show":
        sys.exit(_retrieval_show(args.card))
    if args.command == "retrieval" and args.retrieval_command == "query":
        sys.exit(_retrieval_query(args.kind, args.like, args.text, args.words, args.floor))
    if args.command == "retrieval":
        sys.exit(_retrieval_status())
    if args.command == "site" and args.site_command == "build":
        sys.exit(site.build(args.at, args.dry, args.full, args.listed))
    if args.command == "site" and args.site_command == "show":
        sys.exit(site.show(args.path, args.find))
    if args.command == "site" and args.site_command == "path":
        sys.exit(site.path(args.card))
    if args.command == "site" and args.site_command == "console":
        sys.exit({"token": console.token, "verify": console.verify, "status": console.status}[args.console_command]())
    if args.command == "site" and args.site_command == "indexnow":
        sys.exit(console.send(args.dry))
    if args.command == "site":
        sys.exit(site.get(args.path, args.find, args.expect, args.wait))
    if args.command == "registry":
        sys.exit(registry.check() if args.registry_command == "check" else registry.show())
    if args.command == "ideas" and args.ideas_command == "remove":
        sys.exit(_ideas_remove(args.number, args.argument, args.side, args.reason))
    if args.command == "ideas":
        sys.exit(_ideas_decide(args.ideas_command, args.number))
    if args.command == "cards":
        sys.exit(_cards_remove(args.card, args.reason))
    if args.command == "local":
        sys.exit(_backdate_token(args.at, args.agent, args.days))
    if args.command == "db":
        sys.exit(_db(args.db_command))
    if args.command == "vocab":
        if args.vocab_command == "build":
            sys.exit(_vocab_build(args.lists))
        sys.exit(_vocab(args.vocab_command, getattr(args, "folder", None), getattr(args, "group", "")))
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


def _profile_file(profile: str) -> dict[str, object]:
    """Розібраний deploy/ПРОФІЛЬ.toml; немає файлу чи [env] — ProfileRefused."""
    path = ROOT / "deploy" / f"{profile}.toml"
    if not path.is_file():
        raise ProfileRefused(f"немає профілю deploy/{profile}.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("env"), dict):
        raise ProfileRefused(f"у deploy/{profile}.toml немає [env]")
    return data


# Профіль local — сервер на цій машині, а база й сервіси Google ті самі, що в dev: [env] і [ops] — з dev.
_BASED_ON = {"local": "dev"}
CLOUD_RUN_ONLY = "DB_IAM_USER"


def _cloud_run_only(profile: str) -> str:
    """DB_IAM_USER з [env] профілю (і його основи) — для показу в `vn about`; у середовище vn він не йде."""
    value = ""
    for layer in (name for name in (_BASED_ON.get(profile), profile) if name is not None):
        value = _strings(layer, _profile_file(layer)["env"], "env").get(CLOUD_RUN_ONLY, value)
    return value


def _service(profile: str) -> str:
    """`[ops] service` профілю — назва сервісу Cloud Run (картка 22); local — порожньо: сервер на цій машині."""
    if profile == "local":
        return ""
    return _strings(profile, _profile_file(profile).get("ops"), "ops").get("service", "")


def _apply_profile(profile: str) -> dict[str, str]:
    """[env] з deploy/ПРОФІЛЬ.toml і рядки .env з кореня — у os.environ; DATABASE_URL — лише з .env (немає — порожньо).

    Профіль local спершу бере [env] і [ops] з deploy/dev.toml, а поверх — [env] з deploy/local.toml (`BASE_URL`).
    [ops] ops_account — у IMPERSONATE_SA. DB_IAM_USER у середовище не ставить: Connector — лише для Cloud Run. Повертає [secrets] самого профілю: змінна → назва секрету (без значень).
    Та сама назва з різним значенням у профілі й .env — відмова з назвою файла, звідки значення профілю:
    пріоритету немає, щоб розбіжність не сховалася.
    """
    layers = [name for name in (_BASED_ON.get(profile), profile) if name is not None]
    env: dict[str, str] = {}
    source: dict[str, str] = {}
    secrets: dict[str, str] = {}
    for layer in layers:
        data = _profile_file(layer)
        own = _strings(layer, data["env"], "env")
        if "IMPERSONATE_SA" in own:
            raise ProfileRefused("IMPERSONATE_SA — лише з [ops] ops_account")
        if "DATABASE_URL" in own:
            raise ProfileRefused("DATABASE_URL — лише в .env")
        env.update(own)
        source.update(dict.fromkeys(own, f"deploy/{layer}.toml"))
        account = _strings(layer, data.get("ops"), "ops").get("ops_account", "")
        if account:
            env["IMPERSONATE_SA"] = account
            source["IMPERSONATE_SA"] = f"deploy/{layer}.toml [ops]"
        secrets = _strings(layer, data.get("secrets"), "secrets")
    dotenv = _read_dotenv(ROOT / ".env")
    for name, value in dotenv.items():
        if name in env and env[name] != value:
            raise ProfileRefused(f"{name} різна в .env і {source[name]}")
    os.environ.update(env)
    os.environ.update(dotenv)
    os.environ["DATABASE_URL"] = dotenv.get("DATABASE_URL", "")
    # Connector з IAM — лише для Cloud Run: vn у базу ходить з DATABASE_URL, без .env — ConfigRefused, не IAM.
    os.environ.pop(CLOUD_RUN_ONLY, None)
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
    host = urlsplit(settings.base_url).hostname if settings.base_url else None
    print(f"домен: {host or 'порожньо'}")
    rp_id = settings.rp_id.lower() or host
    print(f"RP ID: {rp_id or 'порожньо'}" + ("" if settings.rp_id else " (хост BASE_URL)"))
    print(f"resource: {settings.base_url + '/mcp' if settings.base_url else 'порожньо'}")
    service = _service(profile)
    print(f"сервіс Cloud Run: {service or ('немає (local: сервер на цій машині)' if profile == 'local' else 'порожньо')}")
    print(f"регіон: {settings.region}")
    print(f"ARMOR_IMAGE_LOCATION: {settings.armor_image_location}")
    print(f"база: {_database(settings.database_url)}")
    print(f"проєкт: {settings.gcp_project or 'порожньо'}")
    print(f"Cloud SQL: {settings.cloudsql_instance or 'порожньо'}")
    print(f"база в Cloud SQL: {settings.db_name or 'порожньо'}")
    print(f"IAM-користувач бази (лише Cloud Run): {_cloud_run_only(profile) or 'порожньо'}")
    print(f"бакет карантину: {settings.quarantine_bucket or 'порожньо'}")
    print(f"бакет оригіналів: {settings.originals_bucket or 'порожньо'}")
    print(f"шаблон Model Armor: {settings.armor_template or 'порожньо'}")
    print(f"колекції: {', '.join(ready.collections(settings)) if settings.collection_prefix else 'порожньо'}")
    print(f"модель: {settings.embedding_model or 'порожньо'}")
    print(f"розмір вектора: {settings.embedding_dim or 'порожньо'}")
    site = f"{settings.site_url} ({settings.site_id or 'SITE_ID порожньо'})" if settings.site_url else "порожньо"
    print(f"сайт: {site}, пошук: {'так' if settings.site_index else 'ні'}")
    print(f"IndexNow: {'так' if settings.indexnow_key else 'ні'}")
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


def _ahead(versions: list[int]) -> str:
    """Рядок про застосовані міграції без файлів (`migrate.ahead`): картка в роботі, ще без коміту."""
    return f"попереду (застосовано, файлів ще немає): {_versions(versions)}" if versions else "попереду: немає"


MIGRATION_HI = 9999


def _migrated(tx: psycopg.Connection[tuple[object, ...]], version: int) -> None:
    """У транзакції міграції від 0002 (є таблиця event) — подія ops.migrated з її номером."""
    if version >= 2:
        append(tx, EventType.OPS_MIGRATED, nums={"migration": Num(version, 1, MIGRATION_HI)})


def _db(command: str) -> int:
    """vn db status | migrate. Помилку бази друкує лише класом і SQLSTATE: текст psycopg може нести рядок з'єднання."""
    return _with_db(f"vn db {command}", lambda conn: _db_status(conn) if command == "status" else _db_migrate(conn))


def _db_migrate(conn: psycopg.Connection[tuple[object, ...]]) -> int:
    """Нові міграції, засів тем (`workshop/topics.py: seed`) однією транзакцією, далі словник з типової теки.

    Відмова словника — код 1.
    """
    new = migrate.apply(conn, then=_migrated)
    print(f"застосовано: {_versions(new)}" if new else "нового немає")
    early = migrate.ahead(conn)
    if early:
        print(_ahead(early))
    with db.transaction(conn) as tx:
        seed_topics(tx)
    print(f"тем: {len(TOPICS)}")
    return _vocab_load(conn, VOCAB_DATA)


def _vocab(command: str, folder: Path | None, group: str) -> int:
    """vn vocab load [--from ТЕКА] | show ГРУПА."""
    if command == "show":
        return _with_db("vn vocab show", lambda conn: _print_lines(vocab.show(conn, group)))
    return _with_db("vn vocab load", lambda conn: _vocab_load(conn, folder or VOCAB_DATA))


def _lang() -> int:
    """vn lang: знахідки кирилиці у файлах, тоді в базі; немає — «кирилиці немає», код 0, є — код 1."""
    try:
        found = lang.files()
    except vocab.VocabRefused as refused:
        print(f"vn lang: словник — {refused}", file=sys.stderr)
        return 1

    def check(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        everything = found + lang.database(conn)
        for line in everything:
            print(line)
        if everything:
            print(f"кирилиця: {len(everything)}")
            return 1
        print("кирилиці немає")
        return 0

    return _with_db("vn lang", check)


def _vocab_build(lists: list[str]) -> int:
    """vn vocab build langs countries: файли без бази; відмова — у stderr, код 1."""
    try:
        lines = vocab.build(dict.fromkeys(lists))
    except vocab.VocabRefused as refused:
        print(f"словник: відмова — {refused}", file=sys.stderr)
        return 1
    return _print_lines(lines)


def _print_lines(lines: list[str]) -> int:
    for line in lines:
        print(line)
    return 0


def _vocab_load(conn: psycopg.Connection[tuple[object, ...]], folder: Path) -> int:
    """Завантаження словника з folder і підсумок; відмова — у stderr, версія словника та сама, код 1."""
    try:
        loaded = vocab.load(conn, folder)
    except vocab.VocabRefused as refused:
        print(f"словник: відмова — {refused}", file=sys.stderr)
        print(f"версія словника: {vocab_version(conn)}")
        return 1
    return _print_lines(loaded.lines())


def _log(command: str, count: int) -> int:
    """vn log tail [N] | verify | replay."""
    if command == "replay":
        return _with_db("vn log replay", _log_replay)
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


REPLAY_SHOWN = 20


def _log_replay(conn: psycopg.Connection[tuple[object, ...]]) -> int:
    """Увесь прохід — один знімок (REPEATABLE READ READ ONLY): спершу log.verify, тоді replay від першого рядка.

    Друкує «збіг» і скільки подій, вітрин, програм і підключених пар — або скільки розбіжностей і до 20 перших
    (таблиця, номер, поле); код 1. Значень token, passkey і ключів не друкує.
    """
    with db.transaction(conn) as tx:
        tx.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        report = verify(tx)
        if report.broken is not None:
            print(f"рядків: {report.rows}")
            print(f"перший зламаний seq: {report.broken}")
            return 1
        state = replay.build(tx)
        diffs = replay.compare(tx, state)
    if diffs:
        print(f"розбіжностей: {len(diffs)}")
        for diff in diffs[:REPLAY_SHOWN]:
            print(diff.text())
        return 1
    print("збіг")
    print(f"подій: {state.events}")
    print(f"вітрин: {len(state.showcases)}")
    print(f"програм: {len(state.clients)}")
    print(f"підключених пар: {sum(state.pairs.values())}")
    print(f"кодів словника: {len(state.codes)}")
    print(f"слів людей: {len(state.texts)}")
    print(f"версій налаштувань (історія до картки 73): {len(state.settings)}")
    print(f"ідей: {len(state.ideas)}")
    print(f"запитів: {len(state.requests)}")
    print(f"повідомлень чату: {len(state.messages)}")
    print(f"підтверджень знайомства: {len(state.confirmations)}")
    return 0


def _probe_existing() -> int:
    """vn probe existing: наявні вітрини vn — перевірочні (`ops/probe.py: existing`). Друкує, скільки вітрин за кожною
    ознакою, скільки позначено зараз і скільки вже були, і номери нерозпізнаних; є нерозпізнані — код 1."""
    command = "vn probe existing"
    try:
        found = probe.existing()
    except (config.ConfigRefused, db.DatabaseUnreachable, psycopg.Error) as error:
        print(f"{command}: база не прочитана ({type(error).__name__})", file=sys.stderr)
        return 1
    for sign, count in found.by_sign.items():
        print(f"{sign}: {count}")
    print(f"позначено зараз: {found.marked}")
    print(f"уже були позначені: {found.already}")
    print(f"не розпізнано: {len(found.unknown)}")
    for number in found.unknown:
        print(f"  {number}")
    return 1 if found.unknown else 0


def _ideas_decide(decision: str, number: int) -> int:
    """vn ideas accept|decline N: одна транзакція (`workshop/decide.py`). Відмова — «відмова: код поле», код 0, як
    відмови `human put`; збій Agent Retrieval — код 1, нічого не записано."""

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        try:
            with db.transaction(conn) as tx:
                done = decide.accept(tx, number) if decision == "accept" else decide.decline(tx, number)
        except retrieval_client.RetrievalFailed as failed:
            print(f"vn ideas {decision}: Agent Retrieval — {failed}; нічого не записано", file=sys.stderr)
            return 1
        if isinstance(done, Refusal):
            print(f"ідея {number}: відмова — {done.code.value} {done.field or ''}".rstrip())
            return 0
        print(f"ідея {done.idea}: {done.state}")
        print(f"тема: {done.topic}")
        print(f"об'єкт у колекції Майстерні: {done.state if done.collection else 'немає (ідея до картки 34)'}")
        print("нової версії налаштування немає: важелів немає (картка 73)")
        if done.state == decide.ACCEPTED and done.topic == decide.NEW_TOPIC:
            print("нова тема: рядок у TOPICS у settings/start.py лише з назвою від власника, тоді vn db migrate")
        return 0

    return _with_db(f"vn ideas {decision}", run)


def _cards_remove(card: str, reason: str) -> int:
    """vn cards remove c-… --for ПРИЧИНА: одна транзакція (`cards/remove.py`). Друкує номер, стан, причину й «текст
    стерто»; відмова — «відмова: код поле», код 1; збій Agent Retrieval — код 1, нічого не записано."""

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        try:
            with db.transaction(conn) as tx:
                done = card_remove.remove(tx, card, reason)
        except retrieval_client.RetrievalFailed as failed:
            print(f"vn cards remove: Agent Retrieval — {failed}; нічого не записано", file=sys.stderr)
            return 1
        if isinstance(done, Refusal):
            print(f"картка: відмова — {done.code.value} {done.field or ''}".rstrip())
            return 1
        print(f"картка: {done.card.value}")
        print(f"стан: {done.state}")
        print(f"причина: {done.reason}")
        print(f"текст стерто: {done.text.value}")
        return 0

    return _with_db("vn cards remove", run)


def _ideas_remove(number: int, author: str | None, side: str | None, reason: str) -> int:
    """vn ideas remove N [--argument a-… --side for|against] --for ПРИЧИНА: одна транзакція (`workshop/remove.py`).
    Друкує ідею, чий текст (ідеї чи аргументу), причину й «текст стерто»; відмова — «відмова: код поле», код 1."""

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        with db.transaction(conn) as tx:
            done = idea_remove.remove_text(tx, number, reason, author, side)
        if isinstance(done, Refusal):
            print(f"ідея {number}: відмова — {done.code.value} {done.field or ''}".rstrip())
            return 1
        print(f"ідея: {done.idea}")
        whose = "ідеї" if done.author is None else f"аргументу {done.author.value} ({done.side})"
        print(f"текст: {whose}")
        print(f"причина: {done.reason}")
        print(f"текст стерто: {done.text.value}")
        return 0

    return _with_db("vn ideas remove", run)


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
    """Друкує версію PostgreSQL, базу, адресу, застосовані, нові, змінені й попереду міграції; код 1, якщо є змінені."""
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
    print(_ahead(migrate.ahead(conn)))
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


def _call(
    profile: str,
    method: str,
    path: str,
    params: list[str],
    find: str | None,
    before: list[list[str]] | None = None,
    page: str | None = None,
) -> int:
    """Друкує код, Location, Content-Type, X-Robots-Tag і тіло JSON чи text/plain (для `/v/…` і `/chat/…` — без тіла й
    для JSON, картка 57); з HTML — лише «знайдено» чи «немає» за --find і «раніше»,
    «пізніше» чи «немає» за кожним --before (перше входження РЯДОК1 у тілі — перед першим РЯДОК2; байти, як --find;
    «немає» — котрогось рядка в тілі немає)."""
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
    headers: dict[str, str] = {}
    if page is not None:
        try:
            headers["Cookie"] = _page_cookie(profile, page)
        except AgentMissing as missing:
            print(f"vn call: {missing}", file=sys.stderr)
            return 2
    response = _reach(profile, "vn call", lambda base_url: _request(base_url, method, path, fields, headers))
    if isinstance(response, int):
        return response
    print(f"код: {response.status_code}")
    print(f"Location: {response.headers.get('location', 'немає')}")
    content_type = response.headers.get("content-type", "")
    print(f"Content-Type: {content_type or 'немає'}")
    print(f"X-Robots-Tag: {response.headers.get('x-robots-tag', 'немає')}")
    # Сторінки людей (картка 57): там слова людей і в JSON, а вивід vn читає сесія-agent — лише код і --find.
    people = path.startswith(_PEOPLE_PATHS)
    if not people and content_type.split(";")[0].strip() in ("application/json", "text/plain"):
        print(f"тіло: {response.text}")
    if find is not None:
        seen = find.encode("utf-8")
        raw = b"\n".join(name + b": " + value for name, value in response.headers.raw)
        print(f"{find}: {'знайдено' if seen in raw or seen in response.content else 'немає'}")
    for first, second in before or []:
        print(f"{first} перед {second}: {_order(response.content, first, second)}")
    return 0


_PEOPLE_PATHS = ("/v/", "/chat/")


def _order(body: bytes, first: str, second: str) -> str:
    """«раніше», коли перше входження `first` у тілі стоїть перед першим `second`, «пізніше» — інакше; «немає» —
    котрогось рядка в тілі немає."""
    at_first = body.find(first.encode("utf-8"))
    at_second = body.find(second.encode("utf-8"))
    if at_first < 0 or at_second < 0:
        return "немає"
    return "раніше" if at_first < at_second else "пізніше"


def _request(
    base_url: str, method: str, path: str, fields: list[tuple[str, str]], headers: dict[str, str] | None = None
) -> httpx.Response:
    """Запит без переходів: для POST поля йдуть у форму, для решти — у рядок запиту."""
    with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
        if method == "POST":
            return client.request(method, path, data=dict(fields), headers=headers)
        return client.request(method, path, params=tuple(fields), headers=headers)


def _page_path(profile: str, name: str) -> Path:
    """.cache/vn/ПРОФІЛЬ/pages/ІМ'Я.json; ім'я не [a-z0-9_-] до 64 знаків — AgentMissing."""
    if _AGENT_NAME.fullmatch(name) is None:
        raise AgentMissing("ІМ'Я — [a-z0-9_-], до 64 знаків")
    return ROOT / ".cache" / "vn" / profile / "pages" / f"{name}.json"


def _page_cookie(profile: str, name: str) -> str:
    """Заголовок `Cookie` сесії з файлу `vn page signin`; немає чи не розбирається — AgentMissing."""
    path = _page_path(profile, name)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise AgentMissing(f"немає .cache/vn/{profile}/pages/{name}.json (спершу vn page signin)") from None
    cookie, value = (data.get("cookie"), data.get("value")) if isinstance(data, dict) else (None, None)
    if not isinstance(cookie, str) or not isinstance(value, str):
        raise AgentMissing(f".cache/vn/{profile}/pages/{name}.json не розбирається")
    return f"{cookie}={value}"


_SIGNIN_FORM = re.compile(r'<form id="signin-form"[^>]* data-challenge="([A-Za-z0-9_-]+)" data-rp-id="([^"]+)"')
_CEREMONY_FIELD = re.compile(r'name="ceremony" value="([A-Za-z0-9_.-]+)"')


_OFF_FORM = re.compile(r'<form class="off" method="post" action="/agents/off"[^>]*>(.*?)</form>', re.DOTALL)
_HIDDEN = re.compile(r'<input type="hidden" name="(client|form)" value="([^"]*)">')


def _page_off(profile: str, name: str, client: str) -> int:
    """Вимкнути програму `client` зі сторінки «Your apps» під сесією ІМ'Я (картка 19): `GET /agents` з cookie
    `vn page signin`, форма «Disconnect» рядка цієї програми (поля `client` і `form`), `POST /agents/off` з тією
    самою cookie. Друкує коди, `Location` і код сторінки (`data-code`), коли не 303; код 0 — лише 303 на /agents."""
    command = "vn page off"
    try:
        cookie = _page_cookie(profile, name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2

    def send(base_url: str) -> tuple[httpx.Response, httpx.Response | None]:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as http:
            shown = http.get("/agents", headers={"Cookie": cookie})
            for block in _OFF_FORM.findall(shown.text):
                fields = {key: html.unescape(value) for key, value in _HIDDEN.findall(block)}
                if fields.get("client") == client and "form" in fields:
                    return shown, http.post("/agents/off", data=fields, headers={"Cookie": cookie})
            return shown, None

    steps = _reach(profile, command, send)
    if isinstance(steps, int):
        return steps
    shown, sent = steps
    print(f"GET /agents: код {shown.status_code}")
    if shown.status_code != 200:
        print(f"Location: {shown.headers.get('location', 'немає')}")
        return 1
    if sent is None:
        print(f"{command}: на сторінці немає кнопки «Disconnect» для {client}", file=sys.stderr)
        return 1
    print(f"POST /agents/off: код {sent.status_code}")
    location = sent.headers.get("location", "")
    print(f"Location: {location or 'немає'}")
    if sent.status_code != 303:
        print(f"код сторінки: {_page_code(sent.text) or 'немає'}")
        return 1
    return 0 if location == config.load().base_url + "/agents" else 1


def _page_chat(profile: str, name: str, number: str, text: str | None, probe_n: int | None) -> int:
    """`vn page chat --page ІМ'Я r-НОМЕР 'ТЕКСТ' | --probe N` (картка 53, `ops/page.py`)."""
    command = "vn page chat"
    if (text is None) == (probe_n is None):
        print(f"{command}: потрібне одне з двох — ТЕКСТ чи --probe N", file=sys.stderr)
        return 2
    try:
        ids.parse("r", number)
        cookie = _page_cookie(profile, name)
    except ValueError:
        print(f"{command}: r-НОМЕР — номер запиту", file=sys.stderr)
        return 2
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    if probe_n is not None:
        try:
            sample = page_ops.probe_sample(probe_n)
        except (armor.ProbesRefused, tomllib.TOMLDecodeError) as refused:
            print(f"{command}: набір не прочитано ({refused})", file=sys.stderr)
            return 2
        if sample is None:
            print(f"{command}: прикладу {probe_n} у наборі немає", file=sys.stderr)
            return 2
        print(f"приклад {probe_n}: {sample.lang} {sample.kind}")
        text = sample.text
    if text is None:
        return 2

    def reach(send: Callable[[str], int]) -> int:
        return _reach(profile, command, send)

    return page_ops.chat(reach, cookie, number, text)


def _page_delete(profile: str, name: str) -> int:
    """`vn page delete --page ІМ'Я` (картка 56, `ops/page.py: delete`): сесія і passkey тієї самої назви."""
    command = "vn page delete"
    try:
        cookie = _page_cookie(profile, name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    key = ROOT / ".cache" / "vn" / profile / "passkeys" / f"{name}.json"
    if not key.is_file():
        print(f"{command}: немає .cache/vn/{profile}/passkeys/{name}.json (спершу vn login new)", file=sys.stderr)
        return 2

    def reach(send: Callable[[str], int]) -> int:
        return _reach(profile, command, send)

    return page_ops.delete(reach, cookie, key)


def _page_signin(profile: str, key_name: str, next_path: str) -> int:
    """Вхід людини на сторінки під ключем програмним passkey ІМ'Я (`GET /signin?next=ШЛЯХ`, підпис
    `ops/passkey.py: sign`, лічильник +1 у файл, `POST /signin`).

    Друкує коди, `Location`, назву cookie і її ознаки (HttpOnly, Secure, SameSite, Path, строк) — без значення;
    на 303 cookie — у .cache/vn/ПРОФІЛЬ/pages/ІМ'Я.json (600), для `vn call … --page ІМ'Я`. Не 303 — код сторінки.
    """
    command = "vn page signin"
    try:
        target = _page_path(profile, key_name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    key = ROOT / ".cache" / "vn" / profile / "passkeys" / f"{key_name}.json"
    if not key.is_file():
        print(f"{command}: немає .cache/vn/{profile}/passkeys/{key_name}.json (спершу vn login new)", file=sys.stderr)
        return 2

    def send(base_url: str) -> tuple[httpx.Response, httpx.Response | None, str]:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
            shown = client.get("/signin", params={"next": next_path})
            form, sealed = _SIGNIN_FORM.search(shown.text), _CEREMONY_FIELD.search(shown.text)
            if shown.status_code != 200 or form is None or sealed is None:
                return shown, None, "на сторінці немає форми входу"
            try:
                signed = passkey.sign(key, {"challenge": form.group(1), "rpId": html.unescape(form.group(2))}, base_url)
            except passkey.PasskeyRefused as refused:
                return shown, None, str(refused)
            data = {"ceremony": sealed.group(1), "credential": json.dumps(signed.credential)}
            return shown, client.post("/signin", data=data), ""

    steps = _reach(profile, command, send)
    if isinstance(steps, int):
        return steps
    shown, entered, refused = steps
    print(f"GET /signin: код {shown.status_code}")
    if entered is None:
        print(f"{command}: {refused}", file=sys.stderr)
        return 1
    print(f"POST /signin: код {entered.status_code}")
    location = entered.headers.get("location", "")
    print(f"Location: {location or 'немає'}")
    if entered.status_code != 303:
        print(f"код сторінки: {_page_code(entered.text) or 'немає'}")
        return 1
    cookies = entered.headers.get_list("set-cookie")
    if len(cookies) != 1:
        print(f"cookie: {len(cookies)} (чекали одну)")
        return 1
    pair, *attributes = (part.strip() for part in cookies[0].split(";"))
    name, _, value = pair.partition("=")
    flags = {attribute.partition("=")[0].lower(): attribute.partition("=")[2] for attribute in attributes}
    print(f"cookie: {name}")
    print(f"HttpOnly: {'так' if 'httponly' in flags else 'ні'}")
    print(f"Secure: {'так' if 'secure' in flags else 'ні'}")
    print(f"SameSite: {flags.get('samesite', 'немає')}")
    print(f"Path: {flags.get('path', 'немає')}")
    print(f"строк: {'є' if 'max-age' in flags or 'expires' in flags else 'немає (сесія браузера)'}")
    secure = config.load().base_url.startswith("https://")
    expected = "__session" if secure else "vitryny"
    print(f"назва cookie: {'як треба' if name == expected else 'не та'} ({expected})")
    if _SECRET.fullmatch(value) is None:
        print("значення cookie: не 32 байти base64url")
        return 1
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(json.dumps({"cookie": name, "value": value}) + "\n")
    print(f"збережено: .cache/vn/{profile}/pages/{key_name}.json (права 600)")
    good = (
        name == expected
        and "httponly" in flags
        and ("secure" in flags) == secure
        and flags.get("samesite", "").lower() == "lax"
        and flags.get("path") == "/"
        and location == config.load().base_url + next_path
    )
    return 0 if good else 1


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
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=_MCP_TIMEOUT) as client:
            return client.post("/mcp", content=body, headers=headers)

    response = _reach(profile, "vn mcp", send)
    if isinstance(response, int):
        return response
    print(f"код: {response.status_code}")
    print(f"WWW-Authenticate: {response.headers.get('www-authenticate', 'немає')}")
    content_type = response.headers.get("content-type", "")
    if content_type.split(";")[0].strip() != "application/json":
        print(f"тіло: {'немає' if not response.content else 'не JSON'}")
    elif rpc_method != "resources/read" or not _resource_lines(response.text):
        print(f"тіло: {response.text}")
    return 0


def _resource_lines(text: str) -> bool:
    """Відповідь `resources/read` з `contents` (картка 57): на кожен запис — uri, MIME, довжина (знаків), sha256
    (UTF-8) і `_meta`, без самого тексту ресурсу. Не такий вигляд (помилка) — False: тоді друкується тіло."""
    try:
        body = json.loads(text)
    except ValueError:
        return False
    result = body.get("result") if isinstance(body, dict) else None
    contents = result.get("contents") if isinstance(result, dict) else None
    if not isinstance(contents, list):
        return False
    print(f"записів: {len(contents)}")
    for item in contents:
        if not isinstance(item, dict):
            print("запис: не об'єкт")
            continue
        resource = item.get("text")
        print(f"uri: {item.get('uri')}")
        print(f"MIME: {item.get('mimeType')}")
        if isinstance(resource, str):
            print(f"довжина: {len(resource)}")
            print(f"sha256: {hashlib.sha256(resource.encode('utf-8')).hexdigest()}")
        else:
            print("текст: немає")
        print(f"_meta: {json.dumps(item.get('_meta'), ensure_ascii=False)}")
    return True


def _agent_path(profile: str, name: str) -> Path:
    """.cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json; ім'я не [a-z0-9_-] до 64 знаків — AgentMissing."""
    if _AGENT_NAME.fullmatch(name) is None:
        raise AgentMissing("ІМ'Я — [a-z0-9_-], до 64 знаків")
    return ROOT / ".cache" / "vn" / profile / "agents" / f"{name}.json"


def _registration(name: str, redirect: str, display: str | None = None) -> dict[str, object]:
    """Тіло POST /register для програми ІМ'Я з однією адресою повернення; `display` — інша client_name."""
    return {
        "client_name": name if display is None else display,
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
    _save_agent(_agent_path(profile, name), {"client_id": client_id, "redirect_uri": redirect})
    print(f"збережено: .cache/vn/{profile}/agents/{name}.json")
    return client_id


def _save_agent(path: Path, data: dict[str, object]) -> None:
    """Файл програми наново, з правами 600 (у ньому token і refresh token)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(json.dumps(data) + "\n")


def _agent_file(profile: str, name: str) -> dict[str, object]:
    """Поля .cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json; немає чи не розбирається — AgentMissing."""
    path = _agent_path(profile, name)
    if not path.is_file():
        raise AgentMissing(f"немає .cache/vn/{profile}/agents/{name}.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise AgentMissing(f".cache/vn/{profile}/agents/{name}.json не розбирається")
    return data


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


def _iss(fields: dict[str, list[str]], base_url: str) -> bool:
    """Чи `iss` переходу — рівно адреса сервера (RFC 9207); друкує «збігся» чи «ні»."""
    same = fields.get("iss") == [base_url]
    print(f"iss: {'збігся' if same else 'ні'}")
    return same


def _keys(showcase: str, credential_id: str) -> tuple[str, str]:
    """«є»/«немає» user handle вітрини і «так»/«ні» — чи ключ синхронізується (`passkey.backed_up`)."""
    try:
        with db.connect() as conn:
            handle = conn.execute("SELECT user_handle FROM showcase WHERE id = %s", (showcase,)).fetchone()
            backed = conn.execute("SELECT backed_up FROM passkey WHERE credential_id = %s", (credential_id,)).fetchone()
    except (config.ConfigRefused, db.DatabaseUnreachable, psycopg.Error) as error:
        return f"не перевірено ({type(error).__name__})", "не перевірено"
    has_handle = handle is not None and isinstance(handle[0], str) and bool(handle[0])
    return ("є" if has_handle else "немає"), ("так" if backed is not None and backed[0] is True else "ні")


def _print_ceremony(profile: str, name: str, state: str, steps: _Ceremony, bad_origin: bool, base_url: str) -> int:
    """Друкує кроки passkey: коди, номер a-…, «код отримано» (сам код — ні), `iss`, user handle і чи ключ
    синхронізується; ключ — у файл, коли сервер прийняв."""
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
        code = _page_code(created.text)
        print(f"код сторінки: {code or 'немає'}")
        print(f"Location: {created.headers.get('location', 'немає')}")
        print(f"вітрину {steps.made.showcase}: {_showcase_exists(steps.made.showcase)}")
        return 0 if bad_origin and created.status_code == 400 and code == "rejection" else 1
    location = created.headers.get("location", "")
    base, _, query = location.partition("?")
    fields = parse_qs(query, keep_blank_values=True)
    codes, states = fields.get("code", []), fields.get("state", [])
    print(f"адреса програми: {'та сама' if base == DEFAULT_REDIRECT else 'інша'}")
    got = len(codes) == 1 and _CODE.fullmatch(codes[0]) is not None
    print("код отримано" if got else "коду немає")
    print(f"state: {'збігся' if states == [state] else 'не збігся'}")
    iss = _iss(fields, base_url)
    print(f"вітрину {steps.made.showcase}: {_showcase_exists(steps.made.showcase)}")
    marked = _probe(steps.made.showcase)
    handle, backed = _keys(steps.made.showcase, steps.made.credential_id)
    print(f"user handle: {handle}")
    print(f"ключ синхронізується: {backed}")
    path = ROOT / ".cache" / "vn" / profile / "passkeys" / f"{name}.json"
    passkey.save(path, steps.made, steps.rp_id)
    print(f"збережено: .cache/vn/{profile}/passkeys/{name}.json")
    good = got and states == [state] and base == DEFAULT_REDIRECT and iss and handle == "є" and marked
    return 0 if good and not bad_origin else 1


def _probe(showcase: str) -> bool:
    """Вітрина, яку створив `vn`, — перевірочна (`ops/probe.py`, картка 42): друкує «probe: так» чи «probe: ні»."""
    try:
        probe.mark(showcase)
        marked = probe.is_probe(showcase)
    except (config.ConfigRefused, db.DatabaseUnreachable, psycopg.Error) as error:
        print(f"probe: не позначено ({type(error).__name__})")
        return False
    print(f"probe: {'так' if marked else 'ні'}")
    return marked


@dataclass(frozen=True)
class _Bad:
    """Що зіпсувати в login new: origin у clientData, code_verifier чи resource у POST /token, client_id документа."""

    origin: bool = False
    verifier: bool = False
    resource: str | None = None
    mismatch: bool = False


def _login_new(
    profile: str,
    name: str,
    pkce: str,
    redirect: str | None,
    until: str | None,
    bad: _Bad,
    kind: str = "dcr",
    display: str | None = None,
) -> int:
    """Реєстрація як vn oauth register, далі GET /authorize з PKCE і state: код, Location і слова сторінок.

    PKCE: verifier — 32 випадкові байти base64url; S256 — challenge sha256 від нього, plain — він сам.
    `--redirect` — адреса в запиті authorize, інша за зареєстровану; `--display` — client_name програми. Друкує
    `Content-Security-Policy`, `X-Frame-Options`, `X-Robots-Tag` і «meta robots noindex: так | ні» (чи є в тілі
    рівно `<meta name="robots" content="noindex">`); слова — кожен рядок `login.*`, `refusal.*` і `site.title` з
    `pages/words.py` (рядок із місцями `{…}` — його шматки між місцями) і прибрані слова попередніх чернеток
    (`_GONE`): «знайдено» чи «немає» в тілі; «хост жирним: так | ні» — чи є `App address: <strong>`;
    «назва на сторінці» — як у реєстрації, очищено (`pages/login.py: shown_name`) чи немає; на сторінці відмови —
    «код сторінки» з `data-code`. Далі options, програмний passkey (`ops/passkey.py`) і
    `POST /passkey/new`: номер a-…, «код отримано», чи збігся `iss`, чи є user handle вітрини і чи ключ
    синхронізується (`passkey.backed_up`); `--bad-origin` — clientData з чужим origin, успіх — сторінка з кодом
    `rejection` і вітрини немає. Без `--until` — ще `POST /token`: «token отримано», token і refresh — у файл
    програми (600), самі token не друкуються; `--bad-verifier` — чужий verifier, `--resource` — інший resource.

    `--client cimd` — без реєстрації: `vn` віддає документ програми (`ops/cimd.py`) на час команди, і `client_id`
    в authorize й `/token` — його адреса; у файл програми йде адреса, друкується k-… з бази. `--mismatch` — у
    документі інший `client_id`: успіх — сторінка 400 `invalid_client`, без `Location`, програми в базі немає.
    """
    command = "vn login new"
    try:
        _agent_path(profile, name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    if bad.origin and until != "code":
        print(f"{command}: --bad-origin — лише з --until code", file=sys.stderr)
        return 2
    if (bad.verifier or bad.resource is not None) and until is not None:
        print(f"{command}: --bad-verifier і --resource — лише без --until", file=sys.stderr)
        return 2
    if bad.mismatch and kind != "cimd":
        print(f"{command}: --mismatch — лише з --client cimd", file=sys.stderr)
        return 2
    if kind == "cimd":
        try:
            with cimd.Documents() as documents:
                address = documents.base + f"/{name}.json"
                claimed = documents.base + f"/{name}-other.json" if bad.mismatch else address
                documents.put(f"{name}.json", cimd.document(claimed, display or name, DEFAULT_REDIRECT))
                return _login_flow(profile, name, pkce, redirect, until, bad, address, documents, display)
        except cimd.Unserved as unserved:
            print(f"{command}: {unserved}", file=sys.stderr)
            return 1
    return _login_flow(profile, name, pkce, redirect, until, bad, None, None, display)


def _print_page(page: httpx.Response) -> str:
    """Заголовки рамки, слова сторінки («знайдено» чи «немає») і код сторінки відмови; повертає текст сторінки."""
    print(f"Content-Security-Policy: {page.headers.get('content-security-policy', 'немає')}")
    print(f"X-Frame-Options: {page.headers.get('x-frame-options', 'немає')}")
    print(f"X-Robots-Tag: {page.headers.get('x-robots-tag', 'немає')}")
    text = page.text
    print(f"meta robots noindex: {'так' if _META_NOINDEX in text else 'ні'}")
    for key, word in WORDS.items():
        if key.startswith(("login.", "refusal.")) or key == "site.title":
            print(f"{word}: {'знайдено' if _has_word(text, word) else 'немає'}")
    for word in _GONE:
        print(f"{word}: {'знайдено' if _has_word(text, word) else 'немає'}")
    if _page_code(text) is None:
        print(f"хост жирним: {'так' if _BOLD_HOST in text else 'ні'}")
    code = _page_code(text)
    if code is not None:
        print(f"код сторінки: {code}")
    return text


def _has_word(text: str, word: str) -> bool:
    """Чи є слово на сторінці (як його екранує `pages/frame.py`); з місцями `{…}` — кожен шматок між ними."""
    pieces = [html.escape(piece, quote=False) for piece in _PLACE.split(word) if piece]
    return all(piece in text for piece in pieces)


def _page_code(text: str) -> str | None:
    """`data-code` сторінки відмови; немає — None."""
    found = _PAGE_CODE.search(text)
    return None if found is None else found.group(1)


def _print_name(text: str, registered: str) -> None:
    """Назва на сторінці: як у реєстрації, очищено (`shown_name`) чи немає — і чи вона справді стоїть у заголовку."""
    shown = shown_name(registered)
    if shown is None:
        seen = _has_word(text, WORDS["login.title_nameless"])
        print(f"назва на сторінці: {'немає' if seen else 'не знайдено'}")
        return
    seen = html.escape(WORDS["login.title"], quote=False).replace("{name}", html.escape(shown)) in text
    if not seen:
        print("назва на сторінці: не знайдено")
        return
    print(f"назва на сторінці: {'як у реєстрації' if shown == registered else 'очищено'}")


def _cimd_program(address: str) -> str | None:
    """k-… програми CIMD з цією адресою в базі; немає — None."""
    with db.connect() as conn:
        row = conn.execute("SELECT id FROM client WHERE cimd_url = %s", (address,)).fetchone()
    return None if row is None else str(row[0])


def _login_flow(
    profile: str,
    name: str,
    pkce: str,
    redirect: str | None,
    until: str | None,
    bad: _Bad,
    address: str | None,
    documents: cimd.Documents | None,
    display: str | None = None,
) -> int:
    """Шлях `vn login new` після вибору, як програма представляється: `address` — адреса документа CIMD, None — DCR."""
    command = "vn login new"
    verifier = random.token_urlsafe(32)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        if pkce == "S256"
        else verifier
    )
    state = random.token_urlsafe(16)

    def send(
        base_url: str,
    ) -> tuple[httpx.Response | None, httpx.Response | None, _Ceremony | None, httpx.Response | None]:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
            registration = None
            if address is None:
                registration = client.post("/register", json=_registration(name, DEFAULT_REDIRECT, display))
                body = registration.json() if registration.status_code == 201 else None
                client_id = body.get("client_id") if isinstance(body, dict) else None
            else:
                client_id = address
            if not isinstance(client_id, str):
                return registration, None, None, None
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
            if until == "page" or page.status_code != 200:
                return registration, page, None, None
            steps = _ceremony(client, base_url, page.text, bad.origin)
            code = _code(steps)
            if until == "code" or code is None:
                return registration, page, steps, None
            form = {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": DEFAULT_REDIRECT,
                "client_id": client_id,
                "code_verifier": random.token_urlsafe(32) if bad.verifier else verifier,
                "resource": bad.resource if bad.resource is not None else base_url + "/mcp",
            }
            return registration, page, steps, client.post("/token", data=form)

    answers = _reach(profile, command, send)
    if isinstance(answers, int):
        return answers
    registration, page, steps, issued = answers
    if registration is not None:
        print("реєстрація:")
        done = _registered(command, profile, name, DEFAULT_REDIRECT, registration)
        if isinstance(done, int):
            return done or 1
    elif address is not None and documents is not None:
        done = address
        print("документ CIMD:")
        print(f"адреса: {address}")
        print(f"client_id у документі: {'інша адреса' if bad.mismatch else 'та сама адреса'}")
        print(f"сервер прочитав документ: {documents.served} раз")
    else:
        return 1
    if page is None:
        return 1
    print("authorize:")
    print(f"код: {page.status_code}")
    print(f"Location: {page.headers.get('location', 'немає')}")
    print(f"Content-Type: {page.headers.get('content-type', 'немає')}")
    text = _print_page(page)
    if page.status_code == 200:
        _print_name(text, display or name)
    if address is not None:
        program = _cimd_program(address)
        print(f"програма в базі: {program or 'немає'}")
    if bad.mismatch:
        refused = _page_code(text) == "invalid_client"
        return 0 if page.status_code == 400 and refused and "location" not in page.headers and program is None else 1
    if until == "page" or page.status_code != 200:
        return 0
    if steps is None:
        print(f"{command}: сторінки входу немає", file=sys.stderr)
        return 1
    code = _print_ceremony(profile, name, state, steps, bad.origin, config.load().base_url)
    if until == "code" or code != 0:
        return code
    if issued is None or steps.made is None:
        print(f"{command}: до /token не дійшло", file=sys.stderr)
        return 1
    # Успіх із поганим verifier — invalid_grant, з іншим resource — invalid_target; інакше — пара token.
    expected = "invalid_grant" if bad.verifier else "invalid_target" if bad.resource is not None else None
    print("token:")
    tokens = _print_tokens(issued)
    if tokens is None:
        return 0 if expected is not None and _error(issued) == expected else 1
    _save_agent(
        _agent_path(profile, name),
        {
            "client_id": done,
            "redirect_uri": DEFAULT_REDIRECT,
            "showcase": steps.made.showcase,
            "token": tokens[0],
            "refresh_token": tokens[1],
        },
    )
    print("token отримано")
    print(f"програма: {done if address is None else _cimd_program(address)}")
    print(f"вітрина: {steps.made.showcase}")
    print(f"збережено: .cache/vn/{profile}/agents/{name}.json (права 600)")
    return 0 if expected is None else 1


def _pkce() -> tuple[str, str]:
    """PKCE S256: verifier — 32 випадкові байти base64url, challenge — sha256 від нього."""
    verifier = random.token_urlsafe(32)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


@dataclass(frozen=True)
class _Entered:
    """Відповіді сервера на `vn login existing` по кроках; None — до кроку не дійшло."""

    registration: httpx.Response
    page: httpx.Response | None = None
    options: httpx.Response | None = None
    signed: passkey.Signed | None = None
    entered: httpx.Response | None = None
    issued: httpx.Response | None = None
    refused: str = ""
    known: httpx.Response | None = None


def _passkey_state(credential_id: str) -> tuple[str, int] | None:
    """Вітрина й `sign_count` passkey у базі; немає — None."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT showcase, sign_count FROM passkey WHERE credential_id = %s", (credential_id,)
        ).fetchone()
    return None if row is None else (str(row[0]), int(str(row[1])))


def _showcases() -> int:
    """Скільки вітрин у базі."""
    with db.connect() as conn:
        row = conn.execute("SELECT count(*) FROM showcase").fetchone()
    return 0 if row is None else int(str(row[0]))


def _login_existing(profile: str, name: str, key_name: str) -> int:
    """Нова програма ІМ'Я входить до наявної вітрини passkey-ем ІМ'Я_PASSKEY («Sign in with a passkey»).

    Реєстрація як `vn oauth register`, `GET /authorize` з PKCE S256 і `state`, `POST /passkey/existing/options`,
    підпис програмним passkey (`ops/passkey.py: sign`, лічильник +1), `POST /passkey/existing/known` («ключ
    відомий: так|ні», як скрипт сторінки перед відправкою) і `POST /passkey/existing`; на 303 — «iss» і `POST
    /token`, token і refresh — у файл програми (600), самі token не друкуються. Друкує номер a-…, `sign_count` у
    базі до й після, скільки вітрин у базі до й після. Файлу passkey немає — `vn` створює ключ сам, не реєструючи
    його на сервері (`passkey.stranger`); успіх тоді — «ключ відомий: ні», 400 з кодом сторінки `rejection` і та
    сама кількість вітрин.
    """
    command = "vn login existing"
    try:
        _agent_path(profile, name)
        _agent_path(profile, key_name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    path = ROOT / ".cache" / "vn" / profile / "passkeys" / f"{key_name}.json"
    verifier, challenge = _pkce()
    state = random.token_urlsafe(16)
    try:
        showcases_before = _showcases()
    except (config.ConfigRefused, db.DatabaseUnreachable, psycopg.Error) as error:
        print(f"{command}: база не прочитана ({type(error).__name__})", file=sys.stderr)
        return 1

    def send(base_url: str) -> _Entered:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
            registration = client.post("/register", json=_registration(name, DEFAULT_REDIRECT))
            body = registration.json() if registration.status_code == 201 else None
            client_id = body.get("client_id") if isinstance(body, dict) else None
            if not isinstance(client_id, str):
                return _Entered(registration)
            params = {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": DEFAULT_REDIRECT,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "resource": base_url + "/mcp",
                "state": state,
            }
            page = client.get("/authorize", params=params)
            found = _FLOW_FIELD.search(page.text) if page.status_code == 200 else None
            if found is None:
                return _Entered(registration, page, refused="на сторінці немає поля flow")
            flow = found.group(1)
            options = client.post("/passkey/existing/options", data={"flow": flow})
            given = options.json() if options.status_code == 200 else None
            if not isinstance(given, dict) or not isinstance(given.get("ceremony"), str):
                return _Entered(registration, page, options, refused="у відповіді немає параметрів")
            given_options = given.get("options")
            if not path.is_file():
                rp_id = given_options.get("rpId") if isinstance(given_options, dict) else None
                passkey.stranger(path, str(rp_id))
                print(f"passkey {key_name}: файлу не було — створено ключ, на сервері не зареєстрований")
            try:
                signed = passkey.sign(path, given_options, base_url)
            except passkey.PasskeyRefused as refused:
                return _Entered(registration, page, options, refused=str(refused))
            known = client.post("/passkey/existing/known", data={"flow": flow, "credential": str(signed.credential["id"])})
            form = {"flow": flow, "ceremony": given["ceremony"], "credential": json.dumps(signed.credential)}
            entered = client.post("/passkey/existing", data=form)
            code = _code(_Ceremony(options, created=entered))
            if code is None:
                return _Entered(registration, page, options, signed, entered, known=known)
            exchange = {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": DEFAULT_REDIRECT,
                "client_id": client_id,
                "code_verifier": verifier,
                "resource": base_url + "/mcp",
            }
            issued = client.post("/token", data=exchange)
            return _Entered(registration, page, options, signed, entered, issued, known=known)

    # sign_count у базі до входу: credential id — з файлу passkey, якщо він уже є.
    before = None
    if path.is_file():
        try:
            known = json.loads(path.read_text(encoding="utf-8")).get("credential_id")
        except (ValueError, AttributeError):
            known = None
        before = _passkey_state(known) if isinstance(known, str) else None
    steps = _reach(profile, command, send)
    if isinstance(steps, int):
        return steps
    print("реєстрація:")
    done = _registered(command, profile, name, DEFAULT_REDIRECT, steps.registration)
    if isinstance(done, int):
        return done or 1
    if steps.page is None:
        return 1
    print("authorize:")
    print(f"код: {steps.page.status_code}")
    print("passkey:")
    if steps.options is not None:
        print(f"/passkey/existing/options: код {steps.options.status_code}")
    if steps.signed is None or steps.entered is None:
        print(f"{command}: {steps.refused}", file=sys.stderr)
        return 1
    signed, entered = steps.signed, steps.entered
    credential_id = str(signed.credential["id"])
    known = _known(steps.known)
    print(f"/passkey/existing/known: код {'немає' if steps.known is None else steps.known.status_code}")
    print(f"ключ відомий: {'так' if known is True else 'ні' if known is False else 'не відповів'}")
    after = _passkey_state(credential_id)
    print(f"вітрина passkey: {signed.showcase or 'немає (сервер про passkey не знає)'}")
    print(f"sign_count у підписі: {signed.sign_count}")
    print(f"sign_count у базі: {'немає' if before is None else before[1]} → {'немає' if after is None else after[1]}")
    print(f"/passkey/existing: код {entered.status_code}")
    showcases_after = _showcases()
    print(f"вітрин у базі: {showcases_before} → {showcases_after}")
    if entered.status_code != 303:
        code = _page_code(entered.text)
        print(f"код сторінки: {code or 'немає'}")
        print(f"Location: {entered.headers.get('location', 'немає')}")
        stranger = signed.showcase is None and known is False
        same_count = showcases_after == showcases_before
        return 0 if stranger and entered.status_code == 400 and code == "rejection" and same_count else 1
    location = entered.headers.get("location", "")
    base, _, query = location.partition("?")
    fields = parse_qs(query, keep_blank_values=True)
    print(f"адреса програми: {'та сама' if base == DEFAULT_REDIRECT else 'інша'}")
    print("код отримано" if fields.get("code") else "коду немає")
    print(f"state: {'збігся' if fields.get('state') == [state] else 'не збігся'}")
    iss = _iss(fields, config.load().base_url)
    if steps.issued is None or after is None:
        print(f"{command}: до /token не дійшло", file=sys.stderr)
        return 1
    print("token:")
    tokens = _print_tokens(steps.issued)
    if tokens is None:
        return 1
    _save_agent(
        _agent_path(profile, name),
        {
            "client_id": done,
            "redirect_uri": DEFAULT_REDIRECT,
            "showcase": after[0],
            "token": tokens[0],
            "refresh_token": tokens[1],
        },
    )
    print("token отримано")
    print(f"програма: {done}")
    print(f"вітрина: {after[0]}")
    print(f"збережено: .cache/vn/{profile}/agents/{name}.json (права 600)")
    grew = before is not None and after[1] > before[1]
    print(f"sign_count: {'виріс' if grew else 'не виріс'}")
    same = after[0] == signed.showcase and fields.get("state") == [state]
    print(f"та сама вітрина: {'так' if after[0] == signed.showcase else 'ні'}")
    return 0 if grew and same and iss and known is True and showcases_after == showcases_before else 1


_DATA_KEY = re.compile(r'data-key="([A-Za-z0-9_-]{43})"')


@dataclass(frozen=True)
class _Keyed:
    """Відповіді сервера на `vn login key` по кроках; None — до кроку не дійшло."""

    page: httpx.Response
    options: httpx.Response | None = None
    known: httpx.Response | None = None
    issued: httpx.Response | None = None
    made: passkey.Made | None = None
    rp_id: str = ""
    refused: str = ""


def _login_key(profile: str, name: str, key_name: str | None) -> int:
    """Код для Muse (картка 20): `GET /connect`, тоді без `--passkey` — `/connect/new/options`, новий програмний
    passkey ІМ'Я (`ops/passkey.py: create`) і `/connect/new` (нова вітрина); з `--passkey` — `/connect/existing/options`,
    підпис наявним passkey, `/connect/existing/known` і `/connect/existing`. Ключ — з елемента `data-key` сторінки;
    a-… і k-… — з бази за sha256 ключа (рядок `token` kind key і вид програми в `client`). Друкує коди,
    `Cache-Control`, «знайдено» чи «немає» для слів `muse.*` і кнопок входу, a-…, k-…, вид програми і «ключ
    отримано»; самого ключа — ні. Ключ, a-… і `client_id` — у .cache/vn/ПРОФІЛЬ/agents/ІМ'Я.json (600), поле `token`
    (для `vn mcp --as`); новий passkey — у .cache/vn/ПРОФІЛЬ/passkeys/ІМ'Я.json."""
    command = "vn login key"
    try:
        _agent_path(profile, name)
        if key_name is not None:
            _agent_path(profile, key_name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    folder = ROOT / ".cache" / "vn" / profile / "passkeys"
    existing = folder / f"{key_name}.json" if key_name is not None else None
    if existing is not None and not existing.is_file():
        print(f"{command}: немає .cache/vn/{profile}/passkeys/{key_name}.json (спершу vn login new)", file=sys.stderr)
        return 2

    def send(base_url: str) -> _Keyed:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
            page = client.get("/connect")
            found = _FLOW_FIELD.search(page.text) if page.status_code == 200 else None
            if found is None:
                return _Keyed(page, refused="на сторінці немає поля flow")
            flow = found.group(1)
            step = "new" if existing is None else "existing"
            options = client.post(f"/connect/{step}/options", data={"flow": flow})
            given = options.json() if options.status_code == 200 else None
            if not isinstance(given, dict) or not isinstance(given.get("ceremony"), str):
                return _Keyed(page, options, refused="у відповіді немає параметрів")
            form = {"flow": flow, "ceremony": given["ceremony"]}
            try:
                if existing is None:
                    made = passkey.create(given.get("options"), base_url)
                    issued = client.post("/connect/new", data={**form, "credential": json.dumps(made.credential)})
                    rp = given["options"]["rp"]["id"]
                    return _Keyed(page, options, issued=issued, made=made, rp_id=str(rp))
                signed = passkey.sign(existing, given.get("options"), base_url)
            except passkey.PasskeyRefused as refused:
                return _Keyed(page, options, refused=str(refused))
            known = client.post("/connect/existing/known", data={"flow": flow, "credential": str(signed.credential["id"])})
            issued = client.post("/connect/existing", data={**form, "credential": json.dumps(signed.credential)})
            return _Keyed(page, options, known, issued)

    steps = _reach(profile, command, send)
    if isinstance(steps, int):
        return steps
    page = steps.page
    print("connect:")
    print(f"GET /connect: код {page.status_code}")
    print(f"Cache-Control: {page.headers.get('cache-control', 'немає')}")
    for key in ("muse.title", "login.sentence", "login.create", "login.how", "login.one_key", "login.existing_ask", "login.existing"):
        print(f"{WORDS[key]}: {'знайдено' if _has_word(page.text, WORDS[key]) else 'немає'}")
    print(f"позначка connect: {'так' if 'data-base="/connect"' in page.text else 'ні'}")
    print("passkey:")
    step = "new" if existing is None else "existing"
    if steps.options is not None:
        print(f"/connect/{step}/options: код {steps.options.status_code}")
    if steps.issued is None:
        print(f"{command}: {steps.refused}", file=sys.stderr)
        return 1
    if steps.known is not None:
        known = _known(steps.known)
        print(f"ключ відомий: {'так' if known is True else 'ні' if known is False else 'не відповів'}")
    issued = steps.issued
    print(f"/connect/{step}: код {issued.status_code}")
    print(f"Cache-Control: {issued.headers.get('cache-control', 'немає')}")
    if issued.status_code != 200:
        print(f"код сторінки: {_page_code(issued.text) or 'немає'}")
        return 1
    for key in ("muse.title", "muse.copy", "muse.once", "muse.lost", "muse.copied", "muse.copy_failed", "muse.where"):
        print(f"{WORDS[key]}: {'знайдено' if _has_word(issued.text, WORDS[key]) else 'немає'}")
    address = config.load().base_url + "/connect"
    print(f"адреса /connect у реченні: {'так' if html.escape(address, quote=True) in issued.text else 'ні'}")
    found_key = _DATA_KEY.findall(issued.text)
    if len(found_key) != 1:
        print("ключа на сторінці немає")
        return 1
    key_value = found_key[0]
    try:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT t.showcase, t.client, c.kind, t.resource FROM token t JOIN client c ON c.id = t.client"
                " WHERE t.hash = %s AND t.kind = 'key' AND t.revoked_at IS NULL",
                (ids.digest(key_value),),
            ).fetchone()
    except (config.ConfigRefused, db.DatabaseUnreachable, psycopg.Error) as error:
        print(f"{command}: база не прочитана ({type(error).__name__})", file=sys.stderr)
        return 1
    if row is None:
        print("у базі ключа немає")
        return 1
    showcase, client_id, kind, resource = (str(value) for value in row)
    print("ключ отримано")
    print(f"вітрина: {showcase}")
    if not _probe(showcase):
        return 1
    print(f"програма: {client_id}")
    print(f"вид програми: {kind}")
    print(f"resource: {'BASE_URL/mcp' if resource == config.load().base_url + '/mcp' else 'інший'}")
    if steps.made is not None:
        passkey.save(folder / f"{name}.json", steps.made, steps.rp_id)
        print(f"вітрина passkey: {steps.made.showcase} ({'та сама' if steps.made.showcase == showcase else 'інша'})")
        print(f"збережено: .cache/vn/{profile}/passkeys/{name}.json")
    _save_agent(_agent_path(profile, name), {"client_id": client_id, "showcase": showcase, "token": key_value})
    print(f"збережено: .cache/vn/{profile}/agents/{name}.json (права 600)")
    no_store = all(response.headers.get("cache-control") == "no-store" for response in (page, issued))
    return 0 if kind == "key" and no_store else 1


def _known(response: httpx.Response | None) -> bool | None:
    """`known` з відповіді `/passkey/existing/known`; не 200 чи не так|ні — None."""
    if response is None or response.status_code != 200:
        return None
    try:
        body = response.json()
    except ValueError:
        return None
    value = body.get("known") if isinstance(body, dict) else None
    return value if isinstance(value, bool) else None


def _code(steps: _Ceremony) -> str | None:
    """Одноразовий код з Location після /passkey/new (303); немає — None."""
    if steps.created is None or steps.created.status_code != 303:
        return None
    _, _, query = steps.created.headers.get("location", "").partition("?")
    codes = parse_qs(query, keep_blank_values=True).get("code", [])
    return codes[0] if len(codes) == 1 and _CODE.fullmatch(codes[0]) is not None else None


def _error(response: httpx.Response) -> str | None:
    """Код `error` відповіді /token; немає — None."""
    try:
        body = response.json()
    except ValueError:
        return None
    error = body.get("error") if isinstance(body, dict) else None
    return error if isinstance(error, str) else None


def _print_tokens(response: httpx.Response) -> tuple[str, str] | None:
    """Друкує код, Cache-Control і поля відповіді /token без самих token; на 200 повертає (access, refresh)."""
    print(f"/token: код {response.status_code}")
    print(f"Cache-Control: {response.headers.get('cache-control', 'немає')}")
    if response.status_code != 200:
        print(f"тіло: {response.text if _error(response) is not None else 'не JSON з error'}")
        return None
    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        print("тіло: не JSON")
        return None
    access, refresh = body.get("access_token"), body.get("refresh_token")
    print(f"token_type: {body.get('token_type')}")
    print(f"expires_in: {body.get('expires_in')}")
    print(f"поля: {', '.join(sorted(body))}")
    if not isinstance(access, str) or not isinstance(refresh, str):
        print("token немає")
        return None
    if _SECRET.fullmatch(access) is None or _SECRET.fullmatch(refresh) is None or access == refresh:
        print("token не 32 байти base64url")
        return None
    return access, refresh


def _login_refresh(profile: str, name: str, old: bool) -> int:
    """POST /token з refresh token програми ІМ'Я: нова пара — у файл, попередній refresh — у old_refresh_token.

    `--old` — ще раз попереднім refresh; успіх — 400 invalid_grant, файл не міняється. Token не друкуються.
    """
    command = "vn login refresh"
    try:
        data = _agent_file(profile, name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    client_id, refresh = data.get("client_id"), data.get("old_refresh_token" if old else "refresh_token")
    if not isinstance(client_id, str) or not isinstance(refresh, str):
        print(f"{command}: у файлі програми немає {'попереднього ' if old else ''}refresh token", file=sys.stderr)
        return 2

    def send(base_url: str) -> httpx.Response:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as client:
            form = {
                "grant_type": "refresh_token",
                "refresh_token": refresh,
                "client_id": client_id,
                "resource": base_url + "/mcp",
            }
            return client.post("/token", data=form)

    response = _reach(profile, command, send)
    if isinstance(response, int):
        return response
    print(f"програма: {client_id}")
    print(f"refresh: {'попередній' if old else 'чинний'}")
    tokens = _print_tokens(response)
    if tokens is None:
        return 0 if old and _error(response) == "invalid_grant" else 1
    if old:
        print("старий refresh ще годиться")
        return 1
    print(f"access: {'новий' if tokens[0] != data.get('token') else 'той самий'}")
    print(f"refresh: {'новий' if tokens[1] != refresh else 'той самий'}")
    _save_agent(
        _agent_path(profile, name),
        {**data, "token": tokens[0], "refresh_token": tokens[1], "old_refresh_token": refresh},
    )
    print("token оновлено")
    print(f"збережено: .cache/vn/{profile}/agents/{name}.json (права 600)")
    return 0


def _backdate_token(profile: str, name: str, days: int) -> int:
    """Лише local: зсуває last_seen access і refresh token програми vn ІМ'Я на D днів назад; подія ops.backdated.

    Програма — лише з .cache/vn/local/agents/ (client_id із файлу): справжніх agents не чіпає. Зсув лягає в
    єдину базу мережі, тож тільки для програм перевірок.
    """
    command = "vn local backdate token"
    if profile != "local":
        print(f"{command}: лише з профілю local", file=sys.stderr)
        return 2
    if days > BACKDATE_DAYS_HI:
        print(f"{command}: D — до {BACKDATE_DAYS_HI}", file=sys.stderr)
        return 2
    try:
        client_id = _agent_file(profile, name).get("client_id")
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2
    try:
        program = Id("k", str(client_id))
    except ValueError:
        print(f"{command}: у файлі програми немає client_id", file=sys.stderr)
        return 2

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        with db.transaction(conn) as tx:
            rows = tx.execute(
                "UPDATE token SET last_seen = last_seen - make_interval(days => %s)"
                " WHERE client = %s AND kind IN ('access', 'refresh') AND last_seen IS NOT NULL RETURNING showcase",
                (days, program.value),
            ).fetchall()
            showcases = {str(row[0]) for row in rows}
            if len(showcases) != 1:
                print(f"{command}: token програми {program.value} немає", file=sys.stderr)
                raise psycopg.Rollback()
            showcase = Id("a", next(iter(showcases)))
            append(
                tx,
                EventType.OPS_BACKDATED,
                showcase=showcase,
                refs=(showcase, program),
                nums={"days": Num(days, 1, BACKDATE_DAYS_HI)},
            )
        if len(showcases) != 1:
            return 1
        print(f"програма: {program.value}")
        print(f"вітрина: {showcase.value}")
        print(f"зсунуто рядків token: {len(rows)} на {days} дн. назад")
        print("подія: ops.backdated")
        return 0

    return _with_db(command, run)


BACKDATE_SHOWCASE = "backdate.showcase"  # код ops.backdated, за яким `ops/replay.py` зсуває created_at вітрини


def _backdate_showcase(profile: str, name: str, days: int) -> int:
    """Лише local: зсуває created_at вітрини програми vn ІМ'Я на D днів назад; подія ops.backdated.

    Вітрина — з живого access token програми з .cache/vn/local/agents/ у базі: вітрина пробного agent, не людини.
    Зсув лягає в єдину базу мережі, тож тільки для вітрин перевірок; `a1` і `b1` — ні (Docs/conventions.md, «`vn`»).
    """
    command = "vn local backdate showcase"
    if profile != "local":
        print(f"{command}: лише з профілю local", file=sys.stderr)
        return 2
    if days > BACKDATE_DAYS_HI:
        print(f"{command}: D — до {BACKDATE_DAYS_HI}", file=sys.stderr)
        return 2
    try:
        token = _agent_token(profile, name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        with db.transaction(conn) as tx:
            row = tx.execute(
                "SELECT showcase FROM token WHERE hash = %s AND kind = 'access' AND revoked_at IS NULL",
                (ids.digest(token),),
            ).fetchone()
            if row is None or not isinstance(row[0], str):
                print(f"{command}: живого token програми {name} у базі немає", file=sys.stderr)
                return 1
            showcase = Id("a", row[0])
            moved = tx.execute(
                "UPDATE showcase SET created_at = created_at - make_interval(days => %s) WHERE id = %s"
                " RETURNING created_at",
                (days, showcase.value),
            ).fetchone()
            if moved is None:
                print(f"{command}: вітрини {showcase.value} немає", file=sys.stderr)
                raise psycopg.Rollback()
            append(
                tx,
                EventType.OPS_BACKDATED,
                showcase=showcase,
                refs=(showcase,),
                codes=(Code(BACKDATE_SHOWCASE),),
                nums={"days": Num(days, 1, BACKDATE_DAYS_HI)},
            )
        if moved is None:
            return 1
        print(f"вітрина: {showcase.value}")
        print(f"created_at зсунуто на {days} дн. назад")
        print("подія: ops.backdated (backdate.showcase)")
        return 0

    return _with_db(command, run)


BACKDATE_CARD = "backdate.card"  # код ops.backdated, за яким `ops/replay.py` зсуває created_at і expires_at картки


def _backdate_card(profile: str, number: str, name: str, days: int) -> int:
    """Лише local: зсуває created_at і expires_at картки c-НОМЕР вітрини програми vn ІМ'Я на D днів назад; подія
    ops.backdated (refs c-, codes backdate.card, nums days).

    Вітрина — з живого access token програми з .cache/vn/local/agents/ у базі, як у `backdate showcase`: картка
    пробного agent, не людини. Картки немає — «відмова — absence card», чужа — «відмова — ownership card»; обидві —
    код 1, нічого не записано. Зсув лягає в єдину базу мережі, тож тільки для карток перевірок.
    """
    command = "vn local backdate card"
    if profile != "local":
        print(f"{command}: лише з профілю local", file=sys.stderr)
        return 2
    if days > BACKDATE_DAYS_HI:
        print(f"{command}: D — до {BACKDATE_DAYS_HI}", file=sys.stderr)
        return 2
    try:
        card = Id("c", ids.parse("c", number))
    except ValueError:
        print(f"{command}: не номер c-", file=sys.stderr)
        return 2
    try:
        token = _agent_token(profile, name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        with db.transaction(conn) as tx:
            row = tx.execute(
                "SELECT showcase FROM token WHERE hash = %s AND kind = 'access' AND revoked_at IS NULL",
                (ids.digest(token),),
            ).fetchone()
            if row is None or not isinstance(row[0], str):
                print(f"{command}: живого token програми {name} у базі немає", file=sys.stderr)
                return 1
            showcase = Id("a", row[0])
            owner = tx.execute("SELECT showcase FROM card WHERE id = %s FOR UPDATE", (card.value,)).fetchone()
            if owner is None:
                print(f"картка {card.value}: відмова — {ErrorCode.ABSENCE.value} card")
                return 1
            if owner[0] != showcase.value:
                print(f"картка {card.value}: відмова — {ErrorCode.OWNERSHIP.value} card")
                return 1
            moved = tx.execute(
                "UPDATE card SET created_at = created_at - make_interval(days => %s),"
                " expires_at = expires_at - make_interval(days => %s) WHERE id = %s RETURNING state",
                (days, days, card.value),
            ).fetchone()
            append(
                tx,
                EventType.OPS_BACKDATED,
                showcase=showcase,
                refs=(card,),
                codes=(Code(BACKDATE_CARD),),
                nums={"days": Num(days, 1, BACKDATE_DAYS_HI)},
            )
        print(f"вітрина: {showcase.value}")
        print(f"картка: {card.value} ({moved[0] if moved is not None else '?'})")
        print(f"created_at і expires_at зсунуто на {days} дн. назад")
        print("подія: ops.backdated (backdate.card)")
        return 0

    return _with_db(command, run)


def _night() -> int:
    """vn night: `jobs/night.py: run` в одній транзакції над єдиною базою з .env (та сама, що в dev); друкує числа."""

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        with db.transaction(conn) as tx:
            counts = night.run(tx)
        print(f"знято карток, чий строк минув: {counts.expired}")
        print(f"строк минув, але не знято (збій Agent Retrieval): {counts.left}")
        print(f"довіра: вітрин {counts.trust.showcases}, з балом понад 0 {counts.trust.nonzero} (подія trust.computed)")
        print("подія: night.ran")
        return 1 if counts.left else 0

    return _with_db("vn night", run)


def _rep_show() -> int:
    """vn rep show: довіра кожної вітрини `active` з таблиці `trust` (картка 55) за балом, тоді номером; рядка немає — 0."""

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        last = conn.execute("SELECT max(at) FROM event WHERE type = %s", (EventType.TRUST_COMPUTED.value,)).fetchone()
        rows = conn.execute(
            "SELECT s.id, coalesce(t.value, 0) AS value FROM showcase s LEFT JOIN trust t ON t.showcase = s.id"
            " WHERE s.state = %s ORDER BY value DESC, s.id",
            (trust.ACTIVE,),
        ).fetchall()
        when = last[0] if last is not None else None
        print(f"останній trust.computed: {when.isoformat() if isinstance(when, datetime) else 'ще не було'}")
        for number, value in rows:
            print(f"{number}: {value}")
        print(f"вітрин: {len(rows)}, з балом понад 0: {sum(1 for _, value in rows if isinstance(value, int) and value > 0)}")
        return 0

    return _with_db("vn rep show", run)


# Літери для `vn human put --chars N`: українська абетка по колу, з пробілом після кожних семи.
_LETTERS = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
_WORD = 7


def _letters(count: int) -> str:
    """Рядок рівно з count знаків: літери абетки по колу, кожен восьмий — пробіл."""
    return "".join(" " if i % (_WORD + 1) == _WORD else _LETTERS[i % len(_LETTERS)] for i in range(count))


# Текст `vn human put --sample html`: розмітка, якої `base/plain.py: fault` не пропускає.
_SAMPLE_HTML = "Привіт, <b>друзі</b>! Пишіть &amp; заходьте"


def _retrieval_status() -> int:
    """Рядок на колекцію: назва, вид і скільки об'єктів, або «немає: причина»; хоч одна відмова — код 1."""
    code = 0
    for kind in retrieval_client.KINDS:
        try:
            name = retrieval_client.collection(kind).rsplit("/", 1)[-1]
            total = retrieval_collections.count(kind)
        except retrieval_client.RetrievalFailed as failed:
            print(f"колекція {kind}: немає: {failed}")
            code = 1
        else:
            print(f"колекція {name} ({kind}): об'єктів {total}")
    return code


# Скільки секунд `vn mcp` чекає відповіді: tool іде до Google кілька разів поспіль (Model Armor, Cloud Storage, модель
# векторів, Agent Retrieval — `card_publish` з картки 41), а local піднімає клієнтів Google з нуля на кожен запуск —
# понад 10 с, як для решти запитів `vn`. Межа Google на кожен виклик — `retrieval/client.py: TIMEOUT`.
_MCP_TIMEOUT = 120

# Скільки знаків `text` друкує `vn retrieval show`.
_SHOW_CHARS = 80


def _retrieval_show(card: str) -> int:
    """Об'єкт картки в колекціях видів (без Майстерні): шукає по черзі; без вектора. Немає ніде чи збій — код 1."""
    try:
        number = ids.parse("c", card)
    except ValueError:
        print("vn retrieval show: не номер c-", file=sys.stderr)
        return 2
    for kind in retrieval_client.KINDS:
        if kind == "workshop":  # колекція Майстерні — ідеї, не картки
            continue
        try:
            found = retrieval_collections.read(kind, number)
            name = retrieval_client.collection(kind).rsplit("/", 1)[-1]
        except retrieval_client.RetrievalFailed as failed:
            print(f"vn retrieval show: Agent Retrieval — {failed}", file=sys.stderr)
            return 1
        if found is None:
            continue
        print(f"колекція: {name}")
        print(f"номер: {found.number}")
        print(f"вид: {found.kind}")
        print(f"мови: {', '.join(found.languages) or '—'}")
        print(f"країна: {found.country or '—'}")
        print(f"стан: {found.state}")
        shown = found.text[:_SHOW_CHARS]
        print(f"text: {shown!r}{' …' if len(found.text) > _SHOW_CHARS else ''}" if found.text else "text: немає")
        return 0
    print(f"{number}: об'єкта немає в жодній колекції видів")
    return 1


def _retrieval_query(kind: str, like: str | None, text: str | None, words: int, floor: int) -> int:
    """`vn retrieval query ВИД [--like ТЕКСТ] [--text ТЕКСТ]`: `retrieval.query` під фільтром стану `active`."""
    if like is None and not text:
        print("vn retrieval query: потрібен --like, --text чи обидва", file=sys.stderr)
        return 2
    try:
        vector = None if like is None else embed([like])[0]
        found = retrieval_collections.query(kind, {"state": "active"}, vector, floor, text, words)
    except retrieval_client.RetrievalFailed as failed:
        print(f"vn retrieval query: Agent Retrieval — {failed}", file=sys.stderr)
        return 1
    except ValueError as refused:
        print(f"vn retrieval query: {refused}", file=sys.stderr)
        return 2
    mode = "гібрид" if vector is not None and text else "за змістом" if vector is not None else "лише за словами"
    print(f"запит: {mode}; знайдено {len(found)}")
    for number, similarity in found:
        print(f"{number}: схожість {'—' if similarity is None else similarity}")
    return 0


def _human_put(profile: str, name: str, words: str, lang: str | None, purpose: str) -> int:
    """`vn human put --as ІМ'Я --lang КОД [--purpose ВИД] 'ТЕКСТ' | --chars N | --sample html`: вітрина — з живого
    access token програми в базі.

    `put_text` (межа — `ARMOR_MAX_CHARS`, Model Armor) — у транзакції `vn`; друкує призначення,
    межу, h-, стан, коди вердикту з `human_text`, «є» чи «немає» об'єкта в карантині й оригіналах і чи складається
    `member_text` (`human/member.py`, автор, мова, речення сервера). Відмова (`length`, `format`, `code`) — код 0
    (це відповідь сервера), `fault` — код 1. Тексту не друкує.
    """
    command = "vn human put"
    try:
        token = _agent_token(profile, name)
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2

    def run(conn: psycopg.Connection[tuple[object, ...]]) -> int:
        row = conn.execute(
            "SELECT showcase FROM token WHERE hash = %s AND kind = 'access' AND revoked_at IS NULL",
            (ids.digest(token),),
        ).fetchone()
        if row is None or not isinstance(row[0], str):
            print(f"{command}: живого token програми {name} у базі немає", file=sys.stderr)
            return 1
        showcase = Id("a", row[0])
        made = ""
        with db.transaction(conn) as tx:
            result = put_text(tx, showcase, words, lang, purpose)
            verdict = None
            if isinstance(result, Put):
                found = tx.execute("SELECT verdict FROM human_text WHERE id = %s", (result.id.value,)).fetchone()
                verdict = found[0] if found is not None else None
                try:
                    shown = member_text(tx, result.id)
                    record = json.loads(encode({"member_text": shown}))["member_text"]
                    notice = "так" if record.get("notice") == TEXTS["member_text.notice"] else "ні"
                    made = f"складено (author {shown.author.value}, lang {shown.lang.value}, notice: {notice})"
                except Unreadable:
                    made = f"не складається ({result.state})"
        print(f"вітрина: {showcase.value}")
        print(f"призначення: {purpose}")
        print(f"межа: {ARMOR_MAX_CHARS}")
        print(f"знаків: {len(words)}")
        if isinstance(result, Refusal):
            print(f"відмова: {result.code.value}" + (f", поле {result.field}" if result.field else ""))
            print("member_text: не складається (відмова)")
            return 1 if result.code == ErrorCode.FAULT else 0
        print(f"номер: {result.id.value}")
        print(f"стан: {result.state}")
        codes = [str(code) for code in verdict] if isinstance(verdict, list) else []
        print(f"вердикт: {', '.join(codes) or 'пройшло'}")
        where = storage.buckets()
        object_name = put_object_name(result.id)
        for label, bucket in (("карантин", where.quarantine), ("оригінали", where.originals)):
            print(f"{label}: {'є' if storage.exists(bucket, object_name) else 'немає'}")
        print(f"member_text: {made}")
        return 0

    try:
        return _with_db(command, run)
    except storage.StorageFailed as failed:
        print(f"{command}: Cloud Storage — {failed}", file=sys.stderr)
        return 1


def _upload(profile: str, agent: str | None, page: str | None, card: str, kind: str, again: bool) -> int:
    """`vn upload --as ІМ'Я | --page ІМ'Я КАРТКА --sample …` (`ops/upload.py`)."""
    command = "vn upload"
    try:
        token = _agent_token(profile, agent or page or "")
        cookie = _page_cookie(profile, page) if page is not None else None
    except AgentMissing as missing:
        print(f"{command}: {missing}", file=sys.stderr)
        return 2

    def reach(send: Callable[[str], int]) -> int:
        return _reach(profile, command, send)

    if cookie is None:
        return upload.by_link(reach, MCP_VERSION, token, card, kind, again)
    if again:
        print(f"{command}: --again — лише з --as", file=sys.stderr)
        return 2
    return upload.by_page(reach, MCP_VERSION, token, cookie, card, kind)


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
