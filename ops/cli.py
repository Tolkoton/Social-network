"""`vn` — команда оператора. Профіль `--at local|dev`: [env] з deploy/ПРОФІЛЬ.toml іде в змінні середовища."""

import argparse
import os
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from vitryny.base import config

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ("local", "dev")


def main() -> None:
    parser = argparse.ArgumentParser(prog="vn", description="Команда оператора мережі вітрин.")
    parser.add_argument("--at", choices=PROFILES, default="local", help="профіль: local (типово) чи dev")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("about", help="профіль, адреса, регіон, база; дві перевірки відмови config.load")
    args = parser.parse_args()
    try:
        _apply_profile(args.at)
    except ProfileMissing as missing:
        print(f"vn: {missing}", file=sys.stderr)
        sys.exit(2)
    if args.command == "about":
        sys.exit(_about(args.at))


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
