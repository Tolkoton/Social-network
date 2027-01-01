"""Підключені програми agents на сервері профілю (`vn agents`, картка 21): лише номери й коди з бази.

База одна на local і dev, тож програма йде в список, лише коли має token з `resource` = BASE_URL профілю + `/mcp`
(dev — адреса Cloud Run, local — localhost). Рядок: k-…, вид (`cimd`, `dcr`, `key`), вітрини a-… її token,
останній візит (найпізніший `last_seen` access чи key token, що мав хоч один виклик) і скільки викликів (сума
`calls` access і key token). Програми, чий `client_id` лежить у `.cache/vn/ПРОФІЛЬ/agents/*.json` чи в
`.cache/vn/ПРОФІЛЬ/canary-clients`, — позначка «vn». Програми canary, що були до цього файла, позначки не мають.
Назв, адрес повернення й адрес CIMD не друкує: їх бачить лише людина на своїх сторінках.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from ops.canary import CLIENTS_FILE
from vitryny.auth.token import ACCESS_KIND, KEY_KIND

Connection = psycopg.Connection[tuple[object, ...]]

_QUERY = (
    "SELECT c.id, c.kind, c.created_at,"
    " array_agg(DISTINCT t.showcase) FILTER (WHERE t.showcase IS NOT NULL),"
    " max(t.last_seen) FILTER (WHERE t.kind = ANY(%(bearer)s) AND t.calls > 0),"
    " coalesce(sum(t.calls) FILTER (WHERE t.kind = ANY(%(bearer)s)), 0)"
    " FROM client c JOIN token t ON t.client = c.id"
    " WHERE t.resource = %(resource)s"
    " GROUP BY c.id, c.kind, c.created_at"
    " ORDER BY c.created_at"
)


def own_clients(root: Path, profile: str) -> set[str]:
    """`client_id` програм `vn`: з `.cache/vn/ПРОФІЛЬ/agents/*.json` (файл, що не розбирається, пропускає) і рядки
    `.cache/vn/ПРОФІЛЬ/canary-clients` (програми `vn canary`, `ops/canary.py: _remember_clients`)."""
    folder = root / ".cache" / "vn" / profile
    listed = folder / CLIENTS_FILE
    found = set(listed.read_text(encoding="utf-8").split()) if listed.is_file() else set()
    for path in sorted((folder / "agents").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        client_id = data.get("client_id") if isinstance(data, dict) else None
        if isinstance(client_id, str):
            found.add(client_id)
    return found


def _when(moment: object) -> str:
    """Час UTC до хвилини або «—»."""
    if not isinstance(moment, datetime):
        return "—"
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def run(conn: Connection, root: Path, profile: str, base_url: str) -> int:
    """Друкує програми з token на BASE_URL + `/mcp`, по рядку на програму, і підсумок; код 0."""
    resource = base_url + "/mcp"
    rows = conn.execute(_QUERY, {"bearer": [ACCESS_KIND, KEY_KIND], "resource": resource}).fetchall()
    own = own_clients(root, profile)
    print(f"профіль: {profile}")
    print(f"resource: {resource}")
    print("програма | вид | вітрини | останній візит | викликів | чия")
    outside = 0
    for client, kind, _created, showcases, last_visit, calls in rows:
        numbers = ", ".join(sorted(str(s) for s in showcases)) if isinstance(showcases, list) and showcases else "—"
        mine = str(client) in own
        outside += 0 if mine else 1
        print(f"{client} | {kind} | {numbers} | {_when(last_visit)} | {calls} | {'vn' if mine else '—'}")
    print(f"програм: {len(rows)}, з них не vn: {outside}")
    return 0
