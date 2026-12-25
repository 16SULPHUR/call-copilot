"""Writes values into a form or a summary, with who they came from."""

from collections.abc import Iterable

from call_copilot.forms.checks import CheckedChange
from call_copilot.forms.tables import FilledField, Source


def fill[Row: FilledField](
    fields: dict[str, Row],
    new_row: type[Row],
    name: str,
    value: str | None,
    source: Source,
    quote: str | None = None,
    line: int | None = None,
) -> None:
    if value is None and source is Source.AI:
        fields.pop(name, None)  # back to a field nobody touched
        return
    row = fields.get(name)
    if row is None:
        row = fields[name] = new_row(name=name)
    row.value, row.source, row.quote, row.line = value, source, quote, line


def fill_from_ai[Row: FilledField](
    fields: dict[str, Row], new_row: type[Row], changes: Iterable[CheckedChange]
) -> None:
    """What a person filled in or emptied stays as it is."""
    for change in changes:
        filled = fields.get(change.name)
        if filled is None or filled.source is Source.AI:
            fill(fields, new_row, change.name, change.value, Source.AI, change.quote, change.line)
