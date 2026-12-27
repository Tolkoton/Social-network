"""`vn` — команда оператора. Профіль `--at local|dev`: [env] з deploy/ПРОФІЛЬ.toml іде в змінні середовища."""

import argparse
import os
import sys
import threading
import time
import tomllib
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

import httpx
import uvicorn

from vitryny.base import config
from vitryny.web.app import create_app

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ("local", "dev")


def main() -> None:
    parser = argparse.ArgumentParser(prog="vn", description="Команда оператора мережі вітрин.")
    parser.add_argument("--at", choices=PROFILES, default="local", help="профіль: local (типово) чи dev")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("about", help="профіль, адреса, регіон, база; дві перевірки відмови config.load")
    commands.add_parser("serve", help="сервер create_app в uvicorn на хості й порті з BASE_URL, без журналу запитів")
    call = commands.add_parser("call", help="запит до сервера: код, Location, Content-Type, тіло JSON")
    call.add_argument("method", metavar="МЕТОД", help="GET, POST, …")
    call.add_argument("path", metavar="ШЛЯХ", help="шлях від BASE_URL, з /")
    call.add_argument("--param", action="append", default=[], metavar="k=v", help="GET — рядок запиту, POST — форма")
    call.add_argument("--find", metavar="РЯДОК", help="чи є рядок у відповіді: «знайдено» чи «немає»")
    args = parser.parse_args()
    try:
        _apply_profile(args.at)
    except ProfileMissing as missing:
        print(f"vn: {missing}", file=sys.stderr)
        sys.exit(2)
    if args.command == "about":
        sys.exit(_about(args.at))
    if args.command == "serve":
        sys.exit(_serve())
    if args.command == "call":
        sys.exit(_call(args.at, args.method, args.path, args.param, args.find))


class ProfileMissing(Exception):
    """Немає файлу профілю або він без [env]."""


def _apply_profile(profile: str) -> None:
    """[env] з deploy/ПРОФІЛЬ.toml — у os.environ; DATABASE_URL — з .cache/vn/ПРОФІЛЬ-database-url (немає — порожньо)."""
    path = ROOT / "deploy" / f"{profile}.toml"
    if not path.is_file():
        raise ProfileMissing(f"немає профілю deploy/{profile}.toml")
    env = tomllib.loads(path.read_text(encoding="utf-8")).get("env")
    if not isinstance(env, dict):
        raise ProfileMissing(f"у deploy/{profile}.toml немає [env]")
    for name, value in env.items():
        if not isinstance(value, str):
            raise ProfileMissing(f"у deploy/{profile}.toml [env] {name} — не рядок")
        os.environ[name] = value
    database_url = ROOT / ".cache" / "vn" / f"{profile}-database-url"
    os.environ["DATABASE_URL"] = database_url.read_text(encoding="utf-8").strip() if database_url.is_file() else ""


def _about(profile: str) -> int:
    """Друкує середовище без секретів і дві відмови; код 1, якщо котрась не відбулася."""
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
    code = 0
    for name, wrong in (("REGION", "us-central1"), ("ARMOR_IMAGE_LOCATION", "us")):
        try:
            config.load({**os.environ, name: wrong})
        except config.ConfigRefused as refused:
            print(f"відмова: {name}={wrong} — {refused}")
        else:
            print(f"не відмовила: {name}={wrong}")
            code = 1
    return code


def _database(url: str) -> str:
    """ХОСТ:ПОРТ/БАЗА без користувача й пароля, або «адреси ще немає»."""
    if not url:
        return "адреси ще немає"
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return "адреса не розбирається"
    name = parts.path.lstrip("/")
    if not host or not port or not name:
        return "адреса неповна"
    return f"{host}:{port}/{name}"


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
    try:
        base_url = config.load().base_url
        if not base_url:
            raise Unservable("BASE_URL порожній")
        try:
            response = _request(base_url, method, path, fields)
        except httpx.ConnectError:
            if profile != "local":
                print("vn call: адреса мовчить", file=sys.stderr)
                return 1
            with _Background(*_host_port()):
                response = _request(base_url, method, path, fields)
    except (config.ConfigRefused, Unservable) as refused:
        print(f"vn call: {refused}", file=sys.stderr)
        return 2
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
