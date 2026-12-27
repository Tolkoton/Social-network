"""Перелік tools: назва, опис `Fixed`, схема входу, обробник → запис `out`.

Результат tool — `structuredContent` із записом і один блок `text` з тим самим записом через `encode`.
Відмова — той самий вигляд із `{"error": {"code", "field"}}` і `isError: true`.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from vitryny.mcp import inputs
from vitryny.mcp.about import about
from vitryny.out.encode import Encoded, Value
from vitryny.out.errors import refusal_record
from vitryny.out.texts import Fixed
from vitryny.out.values import Flag

type Handler = Callable[[Mapping[str, object]], Value]


@dataclass(frozen=True)
class Tool:
    name: Fixed
    description: Fixed
    schema: inputs.Schema
    handler: Handler
    without_token: bool = False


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
    )
}


def list_record() -> Value:
    """Результат `tools/list`."""
    return {
        "tools": tuple(
            {"name": tool.name, "description": tool.description, "inputSchema": tool.schema.json_schema()}
            for tool in TOOLS.values()
        )
    }


def call(tool: Tool, arguments: Mapping[str, object]) -> Value:
    """Результат `tools/call`: замок 1 за схемою, тоді обробник."""
    refusal = inputs.check(tool.schema, arguments)
    if refusal is not None:
        refused: Value = refusal_record(refusal)
        return {"content": (_text(refused),), "structuredContent": refused, "isError": Flag(True)}
    record = tool.handler(arguments)
    return {"content": (_text(record),), "structuredContent": record}


def _text(record: Value) -> Value:
    return {"type": Fixed("mcp.content.text"), "text": Encoded(record)}
