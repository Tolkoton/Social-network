"""`vn site console` і `vn site indexnow` (картка 70): сайт на домені в Google Search Console і IndexNow.

До Google — лише як vitryny-ops (`ready.ops_credentials` з потрібними областями). ДОМЕН — хост `SITE_URL` профілю,
ресурс Search Console — `sc-domain:ДОМЕН`, sitemap — `SITE_URL/sitemap.xml`. Прочитано 2026-12-27:
https://developers.google.com/site-verification/v1/getting_started,
https://developers.google.com/webmaster-tools/v1/api_reference_index, https://www.indexnow.org/documentation.

- `token` — `POST siteVerification/v1/token` (`INET_DOMAIN`, `DNS_TXT`): значення запису TXT (відкрите: лягає в DNS).
- `verify` — `POST siteVerification/v1/webResource?verificationMethod=DNS_TXT`: «підтверджено» чи причина; тоді
  `PUT webmasters/v3/sites/sc-domain:ДОМЕН` і `PUT …/sitemaps/АДРЕСА_SITEMAP` — код кожного. Повтор безпечний.
- `status` — лише читає: `permissionLevel` ресурсу і поля кожного sitemap; ресурсу немає — «ресурсу немає», код 1.
- `indexnow [--dry]` — адреси з живого `SITE_URL/sitemap.xml`, шле `jobs/site/indexnow.py: ping` (по 10 000);
  `--dry` — лише чи сайт віддає `/КЛЮЧ.txt` з ключем і скільки адрес у sitemap.

Адрес пошти (`owners`), token доступу й відповідей Google цілком не друкує; відмова — `ready.reason`, код 1.
"""

import html
import re
import sys
from collections.abc import Mapping
from urllib.parse import quote, urlsplit

import httpx

from ops import ready
from vitryny.base import config
from vitryny.base.config import Settings
from vitryny.jobs.site import indexnow, render
from vitryny.out.texts import Fixed
from vitryny.out.values import LinkRefused, SiteLink

VERIFICATION_SCOPE = "https://www.googleapis.com/auth/siteverification"
WEBMASTERS_SCOPE = "https://www.googleapis.com/auth/webmasters"
TOKEN_URL = "https://www.googleapis.com/siteVerification/v1/token"
RESOURCE_URL = "https://www.googleapis.com/siteVerification/v1/webResource"
SITES_URL = "https://www.googleapis.com/webmasters/v3/sites"
_TIMEOUT = 30.0
_LOC = re.compile(r"<loc>([^<]*)</loc>")
_FIELDS = ("path", "lastSubmitted", "lastDownloaded", "isPending", "errors", "warnings")


class _Refused(Exception):
    """Профіль не годиться для команди (причина — рядком)."""


def _site(command: str) -> tuple[Settings, str] | None:
    """Налаштування й ДОМЕН з `SITE_URL`; не годиться — причина в stderr і None."""
    try:
        settings = config.load()
    except config.ConfigRefused as refused:
        print(f"{command}: {refused}", file=sys.stderr)
        return None
    domain = urlsplit(settings.site_url).hostname if settings.site_url else None
    if not domain:
        print(f"{command}: SITE_URL порожній", file=sys.stderr)
        return None
    return settings, domain


def _resource(domain: str) -> str:
    """Адреса ресурсу `sc-domain:ДОМЕН` у Search Console (закодована)."""
    return f"{SITES_URL}/{quote('sc-domain:' + domain, safe='')}"


def _sitemap_url(settings: Settings) -> str:
    return settings.site_url + render.SITEMAP_PATH


def _why(response: httpx.Response) -> str:
    """Причина відмови Google одним рядком: «КОД СТАН: повідомлення» (без решти тіла)."""
    try:
        error = response.json().get("error", {})
        text = f"{error.get('code', response.status_code)} {error.get('status', '')}: {error.get('message', '')}"
    except (ValueError, AttributeError):
        text = str(response.status_code)
    return ready.reason(RuntimeError(text))


def _call(
    client: httpx.Client, method: str, url: str, token: str, body: Mapping[str, object] | None = None
) -> httpx.Response:
    return client.request(method, url, json=body, headers={"Authorization": f"Bearer {token}"})


def _token(settings: Settings, command: str, scopes: tuple[str, ...]) -> str | None:
    """Token vitryny-ops з областями `scopes`; не вийшло — причина й None."""
    try:
        _, token = ready.ops_credentials(settings, scopes)
    except ready.NotOps as refused:
        print(f"{command}: облікові дані не vitryny-ops: {refused}", file=sys.stderr)
        return None
    return token


def _domain_site(domain: str) -> dict[str, object]:
    return {"site": {"type": "INET_DOMAIN", "identifier": domain}}


def token() -> int:
    """vn site console token: значення запису TXT для ДОМЕНУ."""
    command = "vn site console token"
    found = _site(command)
    if found is None:
        return 2
    settings, domain = found
    access = _token(settings, command, (VERIFICATION_SCOPE,))
    if access is None:
        return 1
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            response = _call(
                client, "POST", TOKEN_URL, access, {**_domain_site(domain), "verificationMethod": "DNS_TXT"}
            )
    except httpx.HTTPError as error:
        print(f"{command}: {type(error).__name__}", file=sys.stderr)
        return 1
    if response.status_code != 200:
        print(f"{command}: {_why(response)}", file=sys.stderr)
        return 1
    try:
        answer = response.json()
    except ValueError:
        answer = None
    value = answer.get("token") if isinstance(answer, dict) else None
    if not isinstance(value, str) or not value:
        print(f"{command}: Google не дав значення", file=sys.stderr)
        return 1
    print(f"домен: {domain}")
    print("запис: TXT на корені домену")
    print(f"значення: {value}")
    return 0


def verify() -> int:
    """vn site console verify: підтвердити ДОМЕН, додати ресурс і sitemap; код кожного кроку."""
    command = "vn site console verify"
    found = _site(command)
    if found is None:
        return 2
    settings, domain = found
    access = _token(settings, command, (VERIFICATION_SCOPE, WEBMASTERS_SCOPE))
    if access is None:
        return 1
    sitemap = _sitemap_url(settings)
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            checked = _call(client, "POST", f"{RESOURCE_URL}?verificationMethod=DNS_TXT", access, _domain_site(domain))
            if checked.status_code != 200:
                print(f"домен {domain}: не підтверджено: {_why(checked)}")
                return 1
            print(f"домен {domain}: підтверджено")
            code = 0
            for what, url in (
                (f"ресурс sc-domain:{domain}", _resource(domain)),
                (f"sitemap {sitemap}", f"{_resource(domain)}/sitemaps/{quote(sitemap, safe='')}"),
            ):
                response = _call(client, "PUT", url, access)
                good = response.status_code in (200, 204)
                print(f"{what}: {response.status_code}" + ("" if good else f": {_why(response)}"))
                code = code if good else 1
    except httpx.HTTPError as error:
        print(f"{command}: {type(error).__name__}", file=sys.stderr)
        return 1
    return code


def status() -> int:
    """vn site console status: рівень доступу до ресурсу і поля кожного sitemap; лише читає."""
    command = "vn site console status"
    found = _site(command)
    if found is None:
        return 2
    settings, domain = found
    access = _token(settings, command, (WEBMASTERS_SCOPE,))
    if access is None:
        return 1
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            site = _call(client, "GET", _resource(domain), access)
            if site.status_code == 404:
                print(f"ресурс sc-domain:{domain}: ресурсу немає")
                return 1
            if site.status_code != 200:
                print(f"ресурс sc-domain:{domain}: {_why(site)}")
                return 1
            print(f"ресурс sc-domain:{domain}: {site.json().get('permissionLevel', 'невідомо')}")
            maps = _call(client, "GET", f"{_resource(domain)}/sitemaps", access)
    except (httpx.HTTPError, ValueError, AttributeError) as error:
        print(f"{command}: {type(error).__name__}", file=sys.stderr)
        return 1
    if maps.status_code != 200:
        print(f"sitemaps: {_why(maps)}")
        return 1
    try:
        answer = maps.json()
    except ValueError:
        answer = None
    listed = answer.get("sitemap", []) if isinstance(answer, dict) else []
    print(f"sitemaps: {len(listed)}")
    for entry in listed:
        if not isinstance(entry, dict):
            continue
        print("  " + ", ".join(f"{name}: {entry.get(name, 'немає')}" for name in _FIELDS))
        for content in entry.get("contents", []) or []:
            if isinstance(content, dict):
                print(f"    {content.get('type', '?')}: submitted {content.get('submitted', 'немає')}")
    return 0


def _paths(body: str, site_url: str) -> list[SiteLink]:
    """Адреси з `<loc>` sitemap як SiteLink; адреса не з `SITE_URL` — _Refused."""
    links: list[SiteLink] = []
    for loc in _LOC.findall(body):
        url = html.unescape(loc).strip()
        if not url.startswith(site_url + "/"):
            raise _Refused(f"у sitemap адреса не з {site_url}")
        try:
            links.append(SiteLink(url.removeprefix(site_url)))
        except LinkRefused as refused:
            raise _Refused(str(refused)) from refused
    return links


def send(dry: bool) -> int:
    """vn site indexnow: адреси з живого sitemap до IndexNow; `--dry` — лише ключ на сайті й скільки адрес."""
    command = "vn site indexnow"
    found = _site(command)
    if found is None:
        return 2
    settings, domain = found
    key = settings.indexnow_key
    if not key:
        print(f"{command}: у профілі немає INDEXNOW_KEY", file=sys.stderr)
        return 1
    try:
        with httpx.Client(timeout=_TIMEOUT, follow_redirects=False) as client:
            sitemap = client.get(_sitemap_url(settings))
            placed = client.get(settings.site_url + indexnow.key_path(key)) if dry else None
    except httpx.HTTPError as error:
        print(f"{command}: {domain}: {type(error).__name__}", file=sys.stderr)
        return 1
    code = 0
    if placed is not None:
        good = placed.status_code == 200 and placed.text.strip() == key
        print(f"ключ на сайті ({indexnow.key_path(key)}): {'є' if good else f'немає (код {placed.status_code})'}")
        code = 0 if good else 1
    if sitemap.status_code != 200:
        print(f"sitemap: код {sitemap.status_code}")
        return 1
    try:
        links = _paths(sitemap.text, settings.site_url)
    except _Refused as refused:
        print(f"sitemap: {refused}")
        return 1
    print(f"адрес у sitemap: {len(links)}")
    if dry:
        return code
    result = indexnow.ping(links)
    if isinstance(result, Fixed):
        words = {"site.indexnow.off": "вимкнено (немає SITE_INDEX)", "site.indexnow.idle": "адрес немає"}
        print(f"indexnow: {words.get(result.key, 'не дійшло')}")
        return 1
    print(f"indexnow: {result.value}")
    return 0 if result.value in indexnow.ACCEPTED else 1
