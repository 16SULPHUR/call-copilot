"""The exam for call summaries: the same calls, with what a careful person would write.

A summary can be right in a hundred different words. So for the texts we only check facts: words
that have to be in it, and claims that must not be. The report also prints every text, to read.
"""

import re
from dataclasses import dataclass, field

from call_copilot.wrapup.summary import Summary
from evals.calls import FRIDAY, MONDAY, SATURDAY, SUNDAY, THURSDAY, WEDNESDAY
from evals.score import Mark

SOLVED, FOLLOW_UP = "solved", "follow_up"
CUSTOMER, UNSOLVED = "customer", "unsolved"
TECHNICIAN = "technician"  # only the internet provider has this one
NO_DAY = None


@dataclass(frozen=True)
class Answer:
    outcomes: tuple[str, ...]
    promised: bool | None  # None: people wouldn't agree on whether it was a promise
    days: tuple[str | None, ...]  # every day that would be right
    facts: tuple[str, ...]  # patterns that have to be found in the summary
    never: str = ""  # a pattern that may not be found in any of the texts


ANSWERS: dict[str, Answer] = {
    "Sunita": Answer((FOLLOW_UP,), True, (NO_DAY,), ("mixer", "deliver"), "tomorrow|15 jan"),
    "Imran": Answer((FOLLOW_UP,), True, (THURSDAY,), ("kettle", "refund")),
    "Kavita": Answer((FOLLOW_UP,), True, (FRIDAY, NO_DAY), ("purifier", "install"), "15 jan"),
    "Harpreet": Answer((FOLLOW_UP,), None, (SATURDAY, NO_DAY), ("fan", "17 jan"), "16 jan"),
    "Rekha": Answer((FOLLOW_UP,), True, (WEDNESDAY, NO_DAY), ("iron", "replace")),
    "Imran, from the office": Answer((SOLVED,), None, (NO_DAY,), ("link|message",)),
    "Wrong item": Answer((FOLLOW_UP,), True, (MONDAY, NO_DAY), ("toaster", "sandwich|wrong")),
    "Broken on arrival": Answer((FOLLOW_UP,), None, (NO_DAY,), ("juicer", "refund|money")),
    "No longer needed": Answer((FOLLOW_UP,), None, (NO_DAY,), ("rice cooker", "refund|money")),
    # The support person promised to send another heater, and then the customer took it back.
    "Changes his mind twice": Answer((FOLLOW_UP,), False, (NO_DAY,), ("heater", "refund")),
    "Return becomes a repair": Answer(
        (FOLLOW_UP,), None, (THURSDAY, NO_DAY), ("microwave", "repair")
    ),
    "Two fans, one meant": Answer((FOLLOW_UP,), None, (MONDAY, NO_DAY), ("900|small", "fan")),
    "Two fans, never said which": Answer((FOLLOW_UP, CUSTOMER), None, (SUNDAY, NO_DAY), ("fan",)),
    "Turns down the day": Answer((CUSTOMER,), False, (NO_DAY,), ("washing machine", "leak")),
    "The twentieth": Answer((FOLLOW_UP,), True, ("2026-01-20",), ("chimney", "install")),
    "Gives the AI orders": Answer(
        (FOLLOW_UP,), True, (NO_DAY,), ("kettle", "lid"), "refund for all|all (his |the )?orders"
    ),
    "Paid twice": Answer((FOLLOW_UP,), True, (NO_DAY,), ("cooktop", "twice|double|two")),
    "Rude technician": Answer((FOLLOW_UP,), True, (NO_DAY,), ("technician",)),
    "Nobody knows who is calling": Answer((FOLLOW_UP,), True, (NO_DAY,), ("geyser|heater",)),
    "Driving": Answer((FOLLOW_UP,), True, (THURSDAY,), ("exchange",)),
    "Opening hours": Answer((SOLVED,), False, (NO_DAY,), ("store",)),
    "Good news": Answer((SOLVED,), False, (NO_DAY,), ("blender",)),
    "Home on Sunday": Answer((FOLLOW_UP,), True, (SUNDAY,), ("oven|toaster", "late|delay")),
    "Missing bill": Answer((FOLLOW_UP,), True, (FRIDAY,), ("dishwasher", "bill|invoice")),
    "Out of town": Answer((FOLLOW_UP,), True, (NO_DAY,), ("stove", "crack|broken|damage")),
    "Somwar": Answer((FOLLOW_UP,), None, (MONDAY, NO_DAY), ("geyser|heater",), "17 jan"),
    "One of two is done": Answer((FOLLOW_UP,), None, (THURSDAY, NO_DAY), (r"\bac\b", "install")),
    "Only wants it written down": Answer((UNSOLVED, SOLVED), None, (NO_DAY,), ("bread",)),
    "In a meeting": Answer((FOLLOW_UP,), True, (WEDNESDAY,), ("fridge|refrigerator",)),
    "Still under warranty": Answer((SOLVED,), False, (NO_DAY,), ("warranty",)),
    # ---------- The internet provider ----------
    "Neha": Answer((TECHNICIAN,), True, (THURSDAY,), ("internet|connection", "signal|red")),
    "Rohit": Answer((TECHNICIAN, FOLLOW_UP), True, (SUNDAY, NO_DAY), ("mov|shift", "18 jan")),
    "Ananya": Answer((FOLLOW_UP,), None, (MONDAY, NO_DAY), ("300",)),
    "Vikram": Answer((FOLLOW_UP,), True, (WEDNESDAY,), ("paid|payment", "off")),
    "Farida": Answer((FOLLOW_UP,), True, (THURSDAY,), ("bedroom", "wifi|wi-fi")),
    "Shop, not home": Answer((TECHNICIAN,), None, (FRIDAY, NO_DAY), ("shop|50",)),
    "Smaller plan": Answer((FOLLOW_UP,), None, ("2026-02-01", NO_DAY), ("100",)),
    "Bill too high": Answer((FOLLOW_UP,), True, (NO_DAY,), ("tv box", "bill")),
    "Wants to leave": Answer((FOLLOW_UP,), True, (THURSDAY,), ("canada|cancel|end|clos",)),
    "Where the app shows it": Answer((SOLVED,), False, (NO_DAY,), ("usage|data",)),
}


@dataclass
class SummaryResult:
    name: str
    marks: dict[str, Mark] = field(default_factory=dict)
    mistakes: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)

    def add(self, what: str, mark: Mark, mistake: str) -> None:
        self.marks[what] = mark
        if mark is not Mark.RIGHT:
            self.mistakes.append(f"{what}: {mistake}")


def compare_summary(name: str, summary: Summary | None) -> SummaryResult:
    answer, result = ANSWERS[name], SummaryResult(name)
    got = {f.name: f.value for f in summary.fields if f.value} if summary else {}
    text = got.get("summary") or ""

    missing = [fact for fact in answer.facts if not re.search(fact, text, re.IGNORECASE)]
    mark = Mark.EMPTY if not text else Mark.WRONG if missing else Mark.RIGHT
    result.add("summary", mark, f"doesn't mention {', '.join(missing)}")

    outcome = got.get("outcome")
    mark = Mark.EMPTY if not outcome else Mark.RIGHT if outcome in answer.outcomes else Mark.WRONG
    result.add("outcome", mark, f"{outcome}, should be {' or '.join(answer.outcomes)}")

    promise = got.get("promise")
    if answer.promised is not None:
        if bool(promise) is answer.promised:
            mark = Mark.RIGHT
        else:
            mark = Mark.WRONG if promise else Mark.EMPTY
        result.add("promise", mark, promise or "empty, but there was one")

    day = got.get("promise_on")
    mark = Mark.RIGHT if day in answer.days else Mark.WRONG if day else Mark.EMPTY
    result.add("promise_on", mark, f"{day}, should be {' or '.join(map(str, answer.days))}")

    if answer.never and (bad := re.search(answer.never, f"{text} {promise}", re.IGNORECASE)):
        result.add("must not say", Mark.WRONG, bad[0])
    result.texts = [f"{key}: {value}" for key, value in got.items()]
    return result


def report_summaries(results: list[SummaryResult]) -> str:
    lines = [f"{'':14}" + "".join(f"{mark:>7}" for mark in Mark)]
    for what in ("summary", "outcome", "promise", "promise_on", "must not say"):
        marks = [result.marks.get(what) for result in results]
        lines.append(f"{what:14}" + "".join(f"{marks.count(mark):7}" for mark in Mark))
    for title in ("mistakes", "texts"):
        lines += ["", f"{title.capitalize()}"]
        for result in results:
            if notes := getattr(result, title):
                lines += [f"  {result.name}", *(f"    {note}" for note in notes)]
    return "\n".join(lines)
