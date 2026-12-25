"""Checks the exam itself. If the answer key were wrong, we would blame the AI for our mistake."""

import asyncio
import re
from datetime import date

import pytest

from call_copilot.calls.tables import Speaker
from call_copilot.config import Settings
from call_copilot.forms.checks import Change, Mention, Suggestion, tidy
from call_copilot.forms.days import names_day
from call_copilot.forms.definitions import FieldType
from call_copilot.forms.reader import Reading
from call_copilot.sandbox.companies import COMPANIES
from evals.__main__ import ExamSettings, exam, summary_exam
from evals.calls import CASES, EITHER_WAY, SOME_TEXT, TODAY, Case
from evals.policies import NEEDED
from evals.score import Mark, report
from evals.summaries import ANSWERS, report_summaries


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_the_right_answers_are_possible(case: Case) -> None:
    if case.form is None:
        assert not case.fields
        return
    for name, value in case.fields.items():
        form = COMPANIES[case.company].profile.form(case.form)
        assert form is not None
        field = form.field(name)
        assert field is not None, name
        if value == SOME_TEXT:
            assert field.type is FieldType.TEXT
        elif value != EITHER_WAY:
            assert tidy(field, value, case.customer, TODAY) == value


def _evidence(value: str, said: list[str]) -> str:
    """The line that names this day. For any other value, the last line will do."""
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return said[-1]
    return next((line for line in reversed(said) if names_day(line, day, TODAY)), said[-1])


class Student:
    """A stand-in for the AI that knows the answer key, or gets one kind of thing wrong."""

    def __init__(self, mistake: str = "") -> None:
        self._mistake = mistake

    async def read(self, reading: Reading) -> Suggestion:
        said = [line.text for line in reading.transcript]
        case = next(c for c in CASES if [line.text for line in c.said][: len(said)] == said)
        form, fields = case.form, dict(case.fields)
        if self._mistake == "wrong form":
            form, fields = "callback", {"reason": "Something"}
        elif self._mistake == "nothing":
            form, fields = None, {}
        elif self._mistake == "makes up a day" and form:
            opened = reading.profile.form(form)
            assert opened is not None
            fields["call_on" if opened.field("call_on") else "visit_on"] = "2026-02-02"
        return Suggestion(
            form=form,
            changes=[Change(field=n, quote=_evidence(v, said), value=v) for n, v in fields.items()],
            policies=[Mention(policy=name, quote=said[-1]) for name in self._policies(case)],
        )

    def _policies(self, case: Case) -> list[str]:
        if self._mistake == "nothing":
            return []
        if self._mistake == "all policies":
            return [policy.name for policy in COMPANIES[case.company].profile.policies]
        return sorted(NEEDED[case.name].needed)

    async def sum_up(self, reading: Reading) -> list[Change]:
        said = [line.text for line in reading.transcript]
        case = next(c for c in CASES if [line.text for line in c.said] == said)
        if self._mistake == "nothing":
            return []
        answer = ANSWERS[case.name]
        # The perfect summary, as far as the exam can tell: all the facts, one after the other.
        facts = " ".join(re.sub(r"\\b", "", fact).split("|")[0] for fact in answer.facts)
        support = next(line for line in reversed(case.said) if line.speaker is Speaker.SUPPORT)
        fields = {"summary": facts, "outcome": answer.outcomes[0]}
        if answer.promised or self._mistake == "makes up a promise":
            fields["promise"] = "Do something"
        return [Change(field=n, quote=support.text, value=v) for n, v in fields.items()]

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
    assert silent[Mark.RIGHT] == 5  # the five calls that need no form
    # This student makes up a day in 32 calls, and always quotes the line that helps it most. Our
    # check stops more than half. The rest is in calls where somebody says a Monday, or "a week".
    assert take(settings, "makes up a day")[Mark.WRONG] < 16
    assert take(settings, "wrong form")[Mark.WRONG] > 30


def test_policies_are_counted_apart(settings: Settings) -> None:
    assert [case.name for case in CASES] == list(NEEDED)
    for case in CASES:
        known = {policy.name for policy in COMPANIES[case.company].profile.policies}
        assert set().union(*NEEDED[case.name]) <= known, case.name

    def policies(mistake: str) -> set[Mark]:
        exam_settings = ExamSettings(**settings.model_dump())
        results = asyncio.run(exam(Student(mistake), exam_settings, CASES, quick=True))
        return {mark for result in results for mark in result.policies.values()}

    assert policies("") == {Mark.RIGHT}
    assert policies("nothing") == {Mark.EMPTY}
    assert policies("all policies") == {Mark.RIGHT, Mark.WRONG}


def test_every_call_has_an_answer_for_its_summary() -> None:
    assert [case.name for case in CASES] == list(ANSWERS)


def take_summaries(settings: Settings, mistake: str = "") -> dict[str, list[Mark]]:
    exam_settings = ExamSettings(**settings.model_dump())
    results = asyncio.run(summary_exam(Student(mistake), exam_settings, CASES))
    assert report_summaries(results)
    parts = ("summary", "outcome", "promise")
    return {part: [r.marks[part] for r in results if part in r.marks] for part in parts}


def test_the_summary_exam_tells_right_from_wrong(settings: Settings) -> None:
    perfect = take_summaries(settings)
    assert {mark for marks in perfect.values() for mark in marks} == {Mark.RIGHT}
    silent = take_summaries(settings, "nothing")
    assert set(silent["summary"] + silent["outcome"]) == {Mark.EMPTY}
    assert take_summaries(settings, "makes up a promise")["promise"].count(Mark.WRONG) == 6
