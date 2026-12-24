"""Compares what was filled in with the right answers, and prints the result.

Wrong and empty are counted apart. An empty field costs the support person a few seconds. A wrong
one may slip through, and then a technician stands at the door on the wrong day.
"""

from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum

from call_copilot.directory import RequestKind
from call_copilot.forms.drafts import Draft
from evals.calls import EITHER_WAY, SOME_TEXT, Case


class Mark(StrEnum):
    RIGHT = "right"
    WRONG = "wrong"
    EMPTY = "empty"


@dataclass
class Result:
    case: Case
    form: Mark
    opened: RequestKind | None
    fields: dict[str, Mark]
    mistakes: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)


def compare(case: Case, draft: Draft | None) -> Result:
    opened = draft.kind if draft else None
    if opened is case.form:
        form = Mark.RIGHT
    else:
        form = Mark.WRONG if opened else Mark.EMPTY
    result = Result(case, form, opened, {})
    if form is not Mark.RIGHT:
        result.mistakes.append(f"form: {opened or 'none'}, should be {case.form or 'none'}")

    filled = {f.name: f for f in draft.fields if f.value} if draft else {}
    for name in [*case.fields, *(name for name in filled if name not in case.fields)]:
        expected = case.fields.get(name)
        got = filled[name].value if name in filled else None
        evidence = f"“{filled[name].quote}”" if name in filled else ""
        if got and expected in (SOME_TEXT, EITHER_WAY):
            result.texts.append(f"{name}: {got}   {evidence}")
        if expected == EITHER_WAY:
            continue
        if got is None:
            result.fields[name] = Mark.EMPTY
            result.mistakes.append(f"{name}: empty, should be {expected}")
        elif expected in (got, SOME_TEXT):
            result.fields[name] = Mark.RIGHT
        else:
            result.fields[name] = Mark.WRONG
            result.mistakes.append(f"{name}: {got}, should be {expected or 'empty'}   {evidence}")
    return result


def report(results: list[Result]) -> str:
    forms = Counter(result.form for result in results)
    fields = Counter(mark for result in results for mark in result.fields.values())
    lines = [f"{'':8}{'right':>7}{'wrong':>7}{'empty':>7}"]
    for name, marks in (("Forms", forms), ("Fields", fields)):
        lines.append(f"{name:8}" + "".join(f"{marks[mark]:7}" for mark in Mark))
    for title, found in (
        ("Mistakes", [(result.case, result.mistakes) for result in results]),
        ("Texts, to read yourself", [(result.case, result.texts) for result in results]),
    ):
        lines += ["", title]
        for case, notes in found:
            if notes:
                lines += [f"  {case.name} ({case.trap})", *(f"    {note}" for note in notes)]
    return "\n".join(lines)
