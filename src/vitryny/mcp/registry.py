"""Перелік tools: назва, опис `Fixed`, схема входу, обробник → запис `out`; ресурси MCP Apps (картка 57, `apps.py`).

Tool з `app` (`view_link`, `inbox`) у `tools/list` має `_meta.ui.resourceUri` = `ui://vitryny/view`.
`resources_record` — результат `resources/list`, `resource_read` — `resources/read` (None — такого ресурсу немає).

Результат tool — `structuredContent` із записом і один блок `text` з тим самим записом через `encode`.
Відмова — той самий вигляд із `{"error": {"code", "field"}}` і `isError: true`: замок 1 за схемою або `Refusal`
від обробника.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from vitryny.auth.token import Access
from vitryny.mcp import apps, inputs
from vitryny.mcp.about import about
from vitryny.mcp.cards import card_publish, card_withdraw, country_codes, kind_codes, upload_link, view_link
from vitryny.mcp.ideas import BY as VOTE_BY
from vitryny.mcp.ideas import SIDES as IDEA_SIDES
from vitryny.mcp.ideas import STATES as IDEA_STATES
from vitryny.mcp.ideas import idea_add, idea_argue, ideas, lang_codes, vote
from vitryny.mcp.me import me
from vitryny.mcp.meet import ANSWERS as REPLY_ANSWERS
from vitryny.mcp.meet import DIRECTIONS as INBOX_DIRECTIONS
from vitryny.mcp.meet import MET as CONFIRM_MET
from vitryny.mcp.meet import confirm, inbox, reply, request
from vitryny.mcp.news import AFTER as NEWS_AFTER
from vitryny.mcp.news import SEQ_HI as NEWS_SEQ_HI
from vitryny.mcp.news import news
from vitryny.mcp.page import my_page
from vitryny.mcp.search import search
from vitryny.mcp.topics import ALL as TOPICS_ALL
from vitryny.mcp.topics import FIELD as TOPICS_FIELD
from vitryny.mcp.topics import subscribe, topic_codes, topics
from vitryny.mcp.vocab import FIELD as VOCAB_FIELD
from vitryny.mcp.vocab import vocab_list
from vitryny.out.encode import Encoded, Value
from vitryny.out.errors import Refusal, refusal_record
from vitryny.out.texts import Fixed
from vitryny.out.values import Flag
from vitryny.settings.start import ARMOR_MAX_CHARS, CARD_TERMS

IDEA_HI = 2**31 - 1  # idea.number — serial
CARD_ID_LENGTH = 14  # c- і 12 цифр (`base/ids.py`)
REQUEST_ID_LENGTH = 14  # r- і 12 цифр (`base/ids.py`)
CURSOR_LENGTH = 43  # курсор `next` — 32 байти base64url (`base/ids.py: secret`)

# Обробник бере `Access` (None — лише для tool з `without_token`) і аргументи; номер вітрини — лише з `Access`.
# Відмова обробника — `Refusal`, з тим самим виглядом, що й відмова за схемою.
type Handler = Callable[[Access | None, Mapping[str, object]], Value | Refusal]


@dataclass(frozen=True)
class Tool:
    name: Fixed
    description: Fixed
    schema: inputs.Schema
    handler: Handler
    without_token: bool = False
    app: bool = False  # віконце MCP Apps `ui://vitryny/view` (картка 57)


TOOLS: dict[str, Tool] = {
    tool.name.text: tool
    for tool in (
        Tool(
            Fixed("tool.about.name"),
            Fixed("tool.about.description"),
            inputs.Schema({}),
            about,
            without_token=True,
        ),
        Tool(Fixed("tool.me.name"), Fixed("tool.me.description"), inputs.Schema({}), me),
        Tool(Fixed("tool.my_page.name"), Fixed("tool.my_page.description"), inputs.Schema({}), my_page),
        Tool(
            Fixed("tool.news.name"),
            Fixed("tool.news.description"),
            inputs.Schema({NEWS_AFTER: inputs.IntField(0, NEWS_SEQ_HI)}, (NEWS_AFTER,)),
            news,
        ),
        Tool(
            Fixed("tool.vocab.name"),
            Fixed("tool.vocab.description"),
            inputs.Schema({VOCAB_FIELD: inputs.TextField(64)}),
            vocab_list,
        ),
        Tool(
            Fixed("tool.card_publish.name"),
            Fixed("tool.card_publish.description"),
            inputs.Schema(
                {
                    "kind": inputs.ChoiceField(kind_codes),
                    "words": inputs.TextField(ARMOR_MAX_CHARS),
                    "lang": inputs.ChoiceField(lang_codes),
                    "langs": inputs.CodeListField(lang_codes, least=1),
                    "country": inputs.ChoiceField(country_codes),
                    "term": inputs.IntChoiceField(CARD_TERMS),
                },
                ("kind", "words", "lang", "langs", "term"),
            ),
            card_publish,
        ),
        Tool(
            Fixed("tool.card_withdraw.name"),
            Fixed("tool.card_withdraw.description"),
            inputs.Schema({"card": inputs.TextField(CARD_ID_LENGTH)}, ("card",)),
            card_withdraw,
        ),
        # `search` після `card_publish`: так canary шукає свою картку (`ops/canary.py: _search`).
        Tool(
            Fixed("tool.search.name"),
            Fixed("tool.search.description"),
            inputs.Schema(
                {
                    "card": inputs.TextField(CARD_ID_LENGTH),
                    # Слова запиту agent: межа — та сама, що в кожного тексту (Model Armor), хоч запит і не
                    # перевіряється ним — його не зберігають і не показують нікому.
                    "query": inputs.TextField(ARMOR_MAX_CHARS),
                    "kind": inputs.ChoiceField(kind_codes),
                    "langs": inputs.CodeListField(lang_codes, least=1),
                    "country": inputs.ChoiceField(country_codes),
                    "cursor": inputs.TextField(CURSOR_LENGTH),
                }
            ),
            search,
        ),
        Tool(
            Fixed("tool.view_link.name"),
            Fixed("tool.view_link.description"),
            inputs.Schema({"card": inputs.TextField(CARD_ID_LENGTH)}, ("card",)),
            view_link,
            app=True,
        ),
        Tool(
            Fixed("tool.upload_link.name"),
            Fixed("tool.upload_link.description"),
            inputs.Schema({"card": inputs.TextField(CARD_ID_LENGTH)}, ("card",)),
            upload_link,
        ),
        Tool(
            Fixed("tool.request.name"),
            Fixed("tool.request.description"),
            inputs.Schema(
                {
                    "card": inputs.TextField(CARD_ID_LENGTH),
                    "other": inputs.TextField(CARD_ID_LENGTH),
                    "words": inputs.TextField(ARMOR_MAX_CHARS),
                    "lang": inputs.ChoiceField(lang_codes),
                },
                ("card", "other", "words", "lang"),
            ),
            request,
        ),
        Tool(
            Fixed("tool.inbox.name"),
            Fixed("tool.inbox.description"),
            inputs.Schema({"direction": inputs.ChoiceField(lambda: INBOX_DIRECTIONS)}, ("direction",)),
            inbox,
            app=True,
        ),
        Tool(
            Fixed("tool.reply.name"),
            Fixed("tool.reply.description"),
            inputs.Schema(
                {
                    "request": inputs.TextField(REQUEST_ID_LENGTH),
                    "answer": inputs.ChoiceField(lambda: REPLY_ANSWERS),
                    "words": inputs.TextField(ARMOR_MAX_CHARS),
                    "lang": inputs.ChoiceField(lang_codes),
                },
                ("request", "answer"),
            ),
            reply,
        ),
        Tool(
            Fixed("tool.confirm.name"),
            Fixed("tool.confirm.description"),
            inputs.Schema(
                {
                    "request": inputs.TextField(REQUEST_ID_LENGTH),
                    "met": inputs.ChoiceField(lambda: CONFIRM_MET),
                    "like": inputs.BoolField(),
                    "words": inputs.TextField(ARMOR_MAX_CHARS),
                    "lang": inputs.ChoiceField(lang_codes),
                },
                ("request", "met"),
            ),
            confirm,
        ),
        Tool(Fixed("tool.topics.name"), Fixed("tool.topics.description"), inputs.Schema({}), topics),
        Tool(
            Fixed("tool.subscribe.name"),
            Fixed("tool.subscribe.description"),
            inputs.Schema({TOPICS_FIELD: inputs.CodeListField(topic_codes, (TOPICS_ALL,))}, (TOPICS_FIELD,)),
            subscribe,
        ),
        # `idea_add` раніше за `ideas`: так canary бачить свою ідею в `member_text` (`ops/canary.py`).
        Tool(
            Fixed("tool.idea_add.name"),
            Fixed("tool.idea_add.description"),
            inputs.Schema(
                {
                    "topic": inputs.ChoiceField(topic_codes),
                    "words": inputs.TextField(ARMOR_MAX_CHARS),
                    "lang": inputs.ChoiceField(lang_codes),
                    "version_of": inputs.IntField(1, IDEA_HI),
                    "combines": inputs.IntPairField(1, IDEA_HI),
                },
                ("topic", "words", "lang"),
            ),
            idea_add,
        ),
        Tool(
            Fixed("tool.ideas.name"),
            Fixed("tool.ideas.description"),
            inputs.Schema(
                {
                    "topic": inputs.ChoiceField(topic_codes),
                    "state": inputs.ChoiceField(lambda: IDEA_STATES),
                    "cursor": inputs.TextField(CURSOR_LENGTH),
                }
            ),
            ideas,
        ),
        Tool(
            Fixed("tool.idea_argue.name"),
            Fixed("tool.idea_argue.description"),
            inputs.Schema(
                {
                    "idea": inputs.IntField(1, IDEA_HI),
                    "side": inputs.ChoiceField(lambda: IDEA_SIDES),
                    "words": inputs.TextField(ARMOR_MAX_CHARS),
                    "lang": inputs.ChoiceField(lang_codes),
                },
                ("idea", "side", "words", "lang"),
            ),
            idea_argue,
        ),
        Tool(
            Fixed("tool.vote.name"),
            Fixed("tool.vote.description"),
            inputs.Schema(
                {
                    "idea": inputs.IntField(1, IDEA_HI),
                    "side": inputs.ChoiceField(lambda: IDEA_SIDES),
                    "by": inputs.ChoiceField(lambda: VOTE_BY),
                },
                ("idea", "side", "by"),
            ),
            vote,
        ),
    )
}


def list_record() -> Value:
    """Результат `tools/list`."""
    return {"tools": tuple(_listed(tool) for tool in TOOLS.values())}


def _listed(tool: Tool) -> Value:
    listed: dict[str, Value] = {
        "name": tool.name,
        "description": tool.description,
        "inputSchema": tool.schema.json_schema(),
    }
    if tool.app:
        listed["_meta"] = apps.tool_meta()
    return listed


_READ_PARAMS = frozenset({"uri", "_meta"})


def resources_record() -> Value:
    """Результат `resources/list`: один ресурс — віконце `ui://vitryny/view`."""
    return {
        "resources": (
            {
                "uri": apps.URI,
                "name": Fixed("mcp.app.name"),
                "title": Fixed("mcp.app.title"),
                "description": Fixed("mcp.app.description"),
                "mimeType": apps.MIME,
                "_meta": apps.meta(),
            },
        )
    }


def resource_params(params: Mapping[str, object]) -> bool:
    """Чи `params` `resources/read` того вигляду: `uri` — рядок, інших полів, крім `_meta`, немає."""
    return set(params) <= _READ_PARAMS and isinstance(params.get("uri"), str)


def resource_read(params: Mapping[str, object]) -> Value | None:
    """Результат `resources/read` для `uri` нашого ресурсу; інший `uri` — None. `uri` відповіді — наш `Fixed`."""
    if params.get("uri") != apps.URI.text:
        return None
    return {
        "contents": (
            {"uri": apps.URI, "mimeType": apps.MIME, "text": Fixed("mcp.app.view.html"), "_meta": apps.meta()},
        )
    }


def call(tool: Tool, access: Access | None, arguments: Mapping[str, object]) -> Value:
    """Результат `tools/call`: замок 1 за схемою, тоді обробник з `Access` token."""
    refusal = inputs.check(tool.schema, arguments)
    if refusal is not None:
        return _refused(refusal)
    record = tool.handler(access, arguments)
    if isinstance(record, Refusal):
        return _refused(record)
    return {"content": (_text(record),), "structuredContent": record}


def _refused(refusal: Refusal) -> Value:
    refused: Value = refusal_record(refusal)
    return {"content": (_text(refused),), "structuredContent": refused, "isError": Flag(True)}


def _text(record: Value) -> Value:
    return {"type": Fixed("mcp.content.text"), "text": Encoded(record)}
