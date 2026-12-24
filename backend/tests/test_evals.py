"""Checks the exam itself. If the answer key were wrong, we would blame the AI for our mistake."""

import asyncio

import pytest

from call_copilot.config import Settings
from call_copilot.directory import RequestKind
from call_copilot.forms.checks import Change, Suggestion, tidy
from call_copilot.forms.definitions import FORMS, FieldType
from call_copilot.forms.reader import Reading
from evals.__main__ import ExamSettings, exam
from evals.calls import CASES, EITHER_WAY, SOME_TEXT, TODAY, Case
from evals.score import Mark, report


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_the_right_answers_are_possible(case: Case) -> None:
    if case.form is None:
        assert not case.fields
        return
    for name, value in case.fields.items():
        field = FORMS[case.form].field(name)
        assert field is not None, name
        if value == SOME_TEXT:
            assert field.type is FieldType.TEXT
        elif value != EITHER_WAY:
            assert tidy(field, value, case.customer, TODAY) == value


class Student:
    """A stand-in for the AI that knows the answer key, or gets one kind of thing wrong."""

    def __init__(self, mistake: str = "") -> None:
        self._mistake = mistake

    async def read(self, reading: Reading) -> Suggestion:
        said = [line.text for line in reading.transcript]
        case = next(c for c in CASES if [line.text for line in c.said][: len(said)] == said)
        form, fields = case.form, dict(case.fields)
        if self._mistake == "wrong form":
            form, fields = RequestKind.CALLBACK, {"reason": "Something"}
        elif self._mistake == "nothing":
            form, fields = None, {}
        elif self._mistake == "makes up a day" and form:
            fields["call_on" if FORMS[form].field("call_on") else "visit_on"] = "2026-02-02"
        return Suggestion(
            form=form,
            changes=[Change(field=n, quote=said[-1], value=v) for n, v in fields.items()],
        )

    async def close(self) -> None: ...


def take(settings: Settings, mistake: str = "") -> dict[Mark, int]:
    exam_settings = ExamSettings(**settings.model_dump())
    results = asyncio.run(exam(Student(mistake), exam_settings, CASES, quick=True))
    assert report(results)
    marks = [mark for result in results for mark in [result.form, *result.fields.values()]]
    return {mark: marks.count(mark) for mark in Mark}


def test_a_perfect_student_gets_everything_right(settings: Settings) -> None:
    marks = take(settings)
    assert marks[Mark.RIGHT] > 80
    assert (marks[Mark.WRONG], marks[Mark.EMPTY]) == (0, 0)


def test_mistakes_are_counted_and_told_apart(settings: Settings) -> None:
    silent = take(settings, "nothing")
    assert silent[Mark.WRONG] == 0
    assert silent[Mark.EMPTY] > 70
    assert silent[Mark.RIGHT] == 3  # the three calls that need no form
    assert take(settings, "makes up a day")[Mark.WRONG] == 19
    assert take(settings, "wrong form")[Mark.WRONG] > 30
