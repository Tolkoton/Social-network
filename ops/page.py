"""`vn page chat` (картка 53): повідомлення в чат `/chat/r-…` під сесією `vn page signin --passkey ІМ'Я`.

`--page ІМ'Я r-НОМЕР 'ТЕКСТ'` чи `--page ІМ'Я r-НОМЕР --probe N` (текст — приклад N з `ops/probes/armor_uk.toml`):
`GET /chat/r-НОМЕР` з cookie сесії, печатка форми (`form`) і `POST /chat/r-НОМЕР` з полями `form` і `text`. Друкує
коди, `Location`, підсумок — «збережено» (303 на чат) чи «відмова — КОД» (`data-code` сторінки), вердикт Model Armor
з події `text.screened` (стан і коди фільтрів) і скільки повідомлень у чаті до й після. Самого тексту не друкує ніде.
Відмова сервера — код 0 (це відповідь сервера); не дійшли до сервера чи немає форми — код 1.
"""

import html
import re
from collections.abc import Callable

import httpx
import psycopg

from ops import armor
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
