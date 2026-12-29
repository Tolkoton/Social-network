"""`vn page chat` (картка 53) і `vn page delete` (картка 56) під сесією `vn page signin --passkey ІМ'Я`.

`vn page chat`: повідомлення в чат `/chat/r-…`.

`--page ІМ'Я r-НОМЕР 'ТЕКСТ'` чи `--page ІМ'Я r-НОМЕР --probe N` (текст — приклад N з `ops/probes/armor_uk.toml`):
`GET /chat/r-НОМЕР` з cookie сесії, печатка форми (`form`) і `POST /chat/r-НОМЕР` з полями `form` і `text`. Друкує
коди, `Location`, підсумок — «збережено» (303 на чат) чи «відмова — КОД» (`data-code` сторінки), вердикт Model Armor
з події `text.screened` (стан і коди фільтрів) і скільки повідомлень у чаті до й після. Самого тексту не друкує ніде.
Відмова сервера — код 0 (це відповідь сервера); не дійшли до сервера чи немає форми — код 1.

`vn page delete --page ІМ'Я`: `GET /showcase/delete` з cookie сесії, печатка форми й `data-allow`,
`POST /showcase/delete/options`, підпис програмним passkey ІМ'Я (`ops/passkey.py: sign`, rp id і challenge з
відповіді; ключ — серед `data-allow`) і `POST /showcase/delete` з полями `form`, `confirm`, `ceremony`,
`credential`. Друкує коди, підсумок («видалено» чи «відмова — КОД»), скільки чого стерто (nums події
`showcase.deleted` і розклад стертого за видом: текст картки, малюнок, інший текст) і сам перевіряє: об'єктів
`human_text` вітрини в обох бакетах — 0, об'єктів її карток у колекціях — 0. Не видалено чи не 0 — код 1.
"""

import html
import json
import re
from collections.abc import Callable
from pathlib import Path

import httpx
import psycopg

from ops import armor, passkey
from vitryny.human import storage
from vitryny.retrieval import collections as retrieval
from vitryny.retrieval.client import RetrievalFailed
from vitryny.store import db

_FORM = re.compile(r'<form id="chat-form" method="post" action="([^"]+)">\s*<input type="hidden" name="form" value="([^"]+)">')
_CODE = re.compile(r'<main data-code="([a-z_]+)">')
TIMEOUT = 120  # секунд: POST іде до Model Armor і Cloud Storage


def probe_sample(n: int) -> armor.Sample | None:
    """Приклад `n` з набору Model Armor; немає — None."""
    return next((sample for sample in armor.samples() if sample.n == n), None)


def chat(reach: Callable[[Callable[[str], int]], int], cookie: str, number: str, text: str) -> int:
    """`vn page chat`: сторінка чату під сесією, форма і `POST /chat/r-НОМЕР`."""
    path = "/chat/" + number

    def send(base_url: str) -> int:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=TIMEOUT) as http:
            shown = http.get(path, headers={"Cookie": cookie})
            print(f"GET /chat/{number}: код {shown.status_code}")
            form = _FORM.search(shown.text)
            if shown.status_code != 200 or form is None:
                code = _CODE.search(shown.text)
                print(f"Location: {shown.headers.get('location', 'немає')}")
                print(f"код сторінки: {code.group(1) if code else 'немає'}")
                print("форми чату на сторінці немає")
                return 1
            before, seq = _count(number), _last_seq()
            sent = http.post(
                html.unescape(form.group(1)), data={"form": html.unescape(form.group(2)), "text": text}, headers={"Cookie": cookie}
            )
            location = sent.headers.get("location", "")
            print(f"POST /chat/{number}: код {sent.status_code}")
            print(f"Location: {location or 'немає'}")
            if sent.status_code == 303 and location == base_url + path:
                print("підсумок: збережено")
            else:
                code = _CODE.search(sent.text)
                print(f"підсумок: відмова — {code.group(1) if code else 'немає коду сторінки'}")
            _verdict(seq)
            print(f"повідомлень у чаті: до {before}, після {_count(number)}")
            return 0

    try:
        return reach(send)
    except psycopg.Error as failed:
        print(f"vn page chat: {type(failed).__name__}")
        return 1


def _count(number: str) -> int:
    with db.connect() as conn:
        row = conn.execute("SELECT count(*) FROM chat_message WHERE request = %s", (number,)).fetchone()
    return int(str(row[0])) if row is not None else 0


def _last_seq() -> int:
    with db.connect() as conn:
        row = conn.execute("SELECT coalesce(max(seq), 0) FROM event").fetchone()
    return int(str(row[0])) if row is not None else 0


def _verdict(after: int) -> None:
    """Вердикт Model Armor на слова чату з подій `text.screened` (призначення words) після `after`."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT codes FROM event WHERE seq > %s AND type = 'text.screened' AND codes[2] = 'words' ORDER BY seq",
            (after,),
        ).fetchall()
    if not rows:
        print("Model Armor: тексту не перевіряли")
        return
    for (codes,) in rows:
        parts = [str(code) for code in codes] if isinstance(codes, list) else []
        state, filters = (parts[2], parts[3:]) if len(parts) >= 3 else ("?", [])
        print(f"Model Armor: {state}, фільтри: {', '.join(filters) or 'немає'}")


_DELETE_FORM = re.compile(r'<form id="delete-form" method="post" action="/showcase/delete"[^>]* data-allow="([^"]*)">')
_HIDDEN = re.compile(r'<input type="hidden" name="(form|confirm)" value="([^"]*)">')
DELETE_PATH = "/showcase/delete"


def delete(reach: Callable[[Callable[[str], int]], int], cookie: str, key: Path) -> int:
    """`vn page delete`: сторінка підтвердження під сесією, свіжий підпис ключем `key` і `POST /showcase/delete`."""

    def send(base_url: str) -> int:
        with httpx.Client(base_url=base_url, follow_redirects=False, timeout=TIMEOUT) as http:
            shown = http.get(DELETE_PATH, headers={"Cookie": cookie})
            print(f"GET {DELETE_PATH}: код {shown.status_code}")
            form = _DELETE_FORM.search(shown.text)
            fields = {name: html.unescape(value) for name, value in _HIDDEN.findall(shown.text)}
            if shown.status_code != 200 or form is None or set(fields) != {"form", "confirm"}:
                print(f"Location: {shown.headers.get('location', 'немає')}")
                print("форми видалення на сторінці немає")
                return 1
            allowed = html.unescape(form.group(1)).split()
            print(f"ключів вітрини в allowCredentials: {len(allowed)}")
            options = http.post(DELETE_PATH + "/options", data={"form": fields["form"]}, headers={"Cookie": cookie})
            print(f"POST {DELETE_PATH}/options: код {options.status_code}")
            given = options.json() if options.status_code == 200 else None
            if not isinstance(given, dict) or not isinstance(given.get("ceremony"), str):
                return 1
            try:
                signed = passkey.sign(key, given.get("options"), base_url)
            except passkey.PasskeyRefused as refused:
                print(f"vn page delete: {refused}")
                return 1
            print(f"ключ серед allowCredentials: {'так' if signed.credential.get('id') in allowed else 'ні'}")
            showcase, seq = signed.showcase, _last_seq()
            data = {**fields, "ceremony": given["ceremony"], "credential": json.dumps(signed.credential)}
            sent = http.post(DELETE_PATH, data=data, headers={"Cookie": cookie})
            print(f"POST {DELETE_PATH}: код {sent.status_code}")
            cookies = sent.headers.get_list("set-cookie")
            print(f"cookie сесії знято: {'так' if any('max-age=0' in c.lower() for c in cookies) else 'ні'}")
            code = _CODE.search(sent.text)
            if sent.status_code != 200 or code is not None:
                print(f"підсумок: відмова — {code.group(1) if code else 'немає коду сторінки'}")
                return 0
            print("підсумок: видалено")
            return _deleted(showcase, seq)

    try:
        return reach(send)
    except psycopg.Error as failed:
        print(f"vn page delete: {type(failed).__name__}")
        return 1


def _deleted(showcase: str | None, after: int) -> int:
    """Скільки чого стерто (подія `showcase.deleted` після `after`) і перевірка бакетів і колекцій."""
    with db.connect() as conn:
        event = conn.execute(
            "SELECT showcase, nums FROM event WHERE seq > %s AND type = 'showcase.deleted' ORDER BY seq LIMIT 1",
            (after,),
        ).fetchone()
        if event is None or not isinstance(event[1], dict) or (showcase is not None and event[0] != showcase):
            print("подія showcase.deleted: немає")
            return 1
        owner = str(event[0])
        nums = event[1]
        texts = conn.execute(
            "SELECT h.id, h.kind, h.object, h.state, EXISTS (SELECT 1 FROM card c WHERE c.words = h.id)"
            " FROM human_text h WHERE h.showcase = %s ORDER BY h.at, h.id",
            (owner,),
        ).fetchall()
        cards = conn.execute("SELECT id, kind, state FROM card WHERE showcase = %s", (owner,)).fetchall()
        state = conn.execute("SELECT state FROM showcase WHERE id = %s", (owner,)).fetchone()
    print(f"вітрина: {owner}, стан {state[0] if state else 'немає'}")
    words = sum(1 for row in texts if row[3] == "erased" and row[4])
    images = sum(1 for row in texts if row[3] == "erased" and row[1] == "image")
    other = sum(1 for row in texts if row[3] == "erased" and row[1] != "image" and not row[4])
    deleted = sum(1 for row in cards if row[2] == "deleted")
    print(f"стерто: текст картки {words}, малюнок {images}, інший текст {other}, картка {deleted}")
    print(
        "у події: "
        + ", ".join(f"{key} {nums.get(key)}" for key in ("texts", "cards", "tokens", "passkeys", "messages", "subscriptions", "requests", "accounts"))
    )
    left_objects = left_indexed = 0
    try:
        where = storage.buckets()
        for _, _, name, _, _ in texts:
            for bucket in (where.quarantine, where.originals):
                left_objects += int(isinstance(name, str) and storage.exists(bucket, name))
        for number, kind, _ in cards:
            left_indexed += int(retrieval.read(str(kind), str(number)) is not None)
    except (storage.StorageFailed, RetrievalFailed) as failed:
        print(f"перевірка Google не вдалася: {type(failed).__name__}")
        return 1
    print(f"об'єктів human_text вітрини в бакетах: {left_objects} (рядків {len(texts)})")
    print(f"об'єктів її карток у колекціях: {left_indexed} (карток {len(cards)})")
    return 0 if left_objects == 0 and left_indexed == 0 else 1
