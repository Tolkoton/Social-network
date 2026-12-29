"""Віконце в чаті — ресурс MCP Apps `ui://vitryny/view` (картка 57; Docs/architecture.md, «Як людина бачить чужі
малюнки»).

Назви полів — з тексту картки 57: SDK `mcp` у `.venv` немає, типів MCP Apps звірити не було з чим; зі специфікацією
MCP Apps їх не звірено (перевірить справжній хост, картка 58).

`resources/list` і `resources/read` — у `registry.py` (`resources_record`, `resource_read`): один ресурс: `uri` `ui://vitryny/view`, `name`, `title`, `description`, `mimeType`
`text/html;profile=mcp-app` і `_meta.ui.csp`: `connectDomains` і `resourceDomains` — лише BASE_URL (`Link("")`).
`resources/read` з цим `uri` — `contents` з одним записом: той самий `uri`, `mimeType`, `text` — сталий файл
`out/apps/view.html` (`Fixed("mcp.app.view.html")`, щоразу ті самі байти) і той самий `_meta`. Інший `uri`, не рядок
чи інші поля `params`, крім `uri` і `_meta`, — `read` дає None, а `mcp/server.py` — помилку `absence` (-32002) чи
`INVALID_PARAMS`. `uri`, що прийшов, у відповідь не йде: `uri` відповіді — наш `Fixed`.

`view_link` і `inbox` у `tools/list` мають `_meta.ui.resourceUri` = `ui://vitryny/view` (`registry.py: Tool.app`);
їхній результат не міняється: `link` і, де є, `member_text`.

Віконце (`view.html`; у файлі коментарів немає — він іде agent як текст сервера, тож опис тут). Говорить із хостом
JSON-RPC через `postMessage` батьківському вікну: `ui/initialize`, тоді `ui/notifications/initialized`;
`ui/notifications/size-changed` після кожної зміни. З `ui/notifications/tool-result` бере `structuredContent`:
`link` (`view_link`) — одна картка; `requests` (`inbox`) — для кожної картки `other` кличе через хост `tools/call`
`view_link` і бере його `link`. Посилання — лише вигляду `https?://ХОСТ/v/РЯДОК43`. На кожну картку — «Open the page»
(`ui/open-link`, не вийшло — `window.open`) і, коли є WebAuthn і `POST /v/РЯДОК/data/options` дав параметри,
«Show with passkey»: `navigator.credentials.get` — перший await у кліку (rp id — з параметрів, хост BASE_URL; user
verification required, `allowCredentials` порожній), тоді `POST /v/РЯДОК/data` (форма `ceremony`, `credential`,
CORS без credentials) і показ: назва виду, текст автора (`textContent`, атрибут `lang` з `member_text.lang`), рядки
Point of interest, Member, Kind, Written in, Speaks, Country (коли є), Open until і малюнки (`data:` з base64).
Будь-яка невдача — кнопка ховається, лишається посилання. Слова віконця — лише сталі англійські (`card.*` з
`pages/words.py`, «Show with passkey», «Open the page»); `innerHTML` немає. Моделі віконце не шле нічого:
`ui/message` та оновлення контексту моделі не вживаються. На запити хоста (`ping`, `ui/resource-teardown`, …) —
порожній `result`.
"""

from vitryny.out.encode import Value
from vitryny.out.texts import Fixed
from vitryny.out.values import Link

URI = Fixed("mcp.app.uri")
MIME = Fixed("mcp.app.mime")


def meta() -> Value:
    """`_meta` ресурсу: `ui.csp` — лише BASE_URL і для з'єднань, і для ресурсів."""
    return {"ui": {"csp": {"connectDomains": (Link(""),), "resourceDomains": (Link(""),)}}}


def tool_meta() -> Value:
    """`_meta` tool з віконцем: `ui.resourceUri`."""
    return {"ui": {"resourceUri": URI}}
