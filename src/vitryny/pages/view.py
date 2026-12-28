"""Сторінка оригіналу картки `/v/РЯДОК` (картка 40; Docs/architecture.md, «Як людина бачить чужі малюнки»; Docs/flow.md,
«Пошук: від кодів до переказу»).

Посилання дає tool `view_link` (`cards/view.py: link`). `GET /v/РЯДОК`: рядок не того виду, token kind `view` немає
чи картка вже не `active` — 404, сторінка відмови `absence` («This page no longer exists»; `frame.refusal`). Інакше
без живої сесії passkey — 302 на `/signin?next=/v/РЯДОК` (`pages/session.py: needed`), у тілі жодного слова картки.
Із сесією будь-якої вітрини — 200, `frame.HEADERS` (`Cache-Control: no-store`; `X-Robots-Tag: noindex` ставить
`web/app.py`): заголовок — назва виду (`vocab.label`); текст картки — `human/member.py: member_text` →
`frame.member` (елемент `data-member-text` з `lang` = мова картки, мовою автора, без перекладу); тоді підписи з
`pages/words.py` (`card.*` — слова сайту з картки 65): Point of interest (c-…), Member (a-…), Kind, Written in (назва
мови тексту), Speaks (назви мов), Country (коли є), Open until (дата словами, UTC). Назви — з `vocab`, усе
екрановано. Малюнки («Pictures») дасть картка 44. Текст, який уже не читається (`Unreadable`), — та сама відмова 404.
"""

from datetime import UTC
from html import escape

from starlette.requests import Request
from starlette.responses import HTMLResponse, Response

from vitryny import vocab
from vitryny.cards import view
from vitryny.human import member
from vitryny.out.errors import ErrorCode
from vitryny.out.values import Code
from vitryny.pages import frame
from vitryny.pages.agents import day
from vitryny.pages.session import needed, session
from vitryny.store import db


def page(request: Request, secret: str) -> Response:
    """`GET /v/РЯДОК`: 404 `absence`, 302 на вхід без сесії чи сторінка картки під сесією."""
    with db.connect() as conn, db.transaction(conn) as tx:
        card = view.opened(tx, secret)
        if card is None:
            return _absent()
        if session(request) is None:
            return needed(view.PATH + secret)
        try:
            text = member.member_text(tx, card.words)
        except member.Unreadable:
            return _absent()

        def name(code: Code) -> str:
            return escape(vocab.label(tx, code).value, quote=True)

        kind = name(card.kind)
        rows = [
            ("card.number", escape(card.card.value, quote=True)),
            ("card.member", escape(card.showcase.value, quote=True)),
            ("card.kind", kind),
            ("card.written_in", name(card.lang)),
            ("card.speaks", ", ".join(name(code) for code in card.langs)),
            *((("card.country", name(card.country)),) if card.country is not None else ()),
            ("card.open_until", escape(day(card.expires_at.astimezone(UTC)), quote=True)),
        ]
    lines = [f"<h1>{kind}</h1>", frame.member(text), "<dl>"]
    for key, value in rows:
        lines += [f"<dt>{frame.word(key)}</dt>", f"<dd>{value}</dd>"]
    lines.append("</dl>")
    return HTMLResponse(frame.document("\n".join(lines) + "\n"), headers=frame.HEADERS)


def _absent() -> HTMLResponse:
    return frame.refusal(ErrorCode.ABSENCE.value, "absence", 404)
