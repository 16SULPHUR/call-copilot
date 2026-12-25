"""What we send to Gemini, and how we read its answers. A small web server plays Google."""

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any

import pytest

from call_copilot.calls.tables import Speaker
from call_copilot.calls.view import Line
from call_copilot.config import Settings
from call_copilot.directory import Customer
from call_copilot.forms.checks import Change, Suggestion
from call_copilot.forms.gemini import GeminiReader
from call_copilot.forms.reader import AiError, Reading, instructions, question
from call_copilot.sandbox.companies.appliances.profile import PROFILE
from call_copilot.wrapup import writer
from tests.test_sandbox import ask

TODAY = date(2026, 12, 23)  # a Wednesday
SAID = [
    Line(number=1, speaker=Speaker.SUPPORT, text="Kaunsa din?", said_at=datetime.now(UTC)),
    Line(number=2, speaker=Speaker.CUSTOMER, text="Saturday", said_at=datetime.now(UTC)),
]


class PretendGoogle(ThreadingHTTPServer):
    status = 200
    reply: Any = None
    received: Any = None

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"

    def answer_with(self, text: str) -> None:
        self.reply = {
            "id": "1",
            "status": "completed",
            "steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}],
        }


class Handler(BaseHTTPRequestHandler):
    server: PretendGoogle

    def do_POST(self) -> None:
        self.server.received = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        body = json.dumps(self.server.reply).encode()
        self.send_response(self.server.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None: ...


@pytest.fixture
def google() -> Iterator[PretendGoogle]:
    with PretendGoogle(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()


def read(address: str) -> Suggestion:
    async def start() -> Suggestion:
        reader = GeminiReader("a-key", "a-model", address)
        try:
            return await reader.read(Reading(TODAY, None, SAID, None, PROFILE))
        finally:
            await reader.close()

    return asyncio.run(start())


def test_asks_for_a_fixed_shape_and_understands_the_answer(google: PretendGoogle) -> None:
    change = {"field": "visit_on", "quote": "Saturday", "value": "2026-12-26"}
    google.answer_with(json.dumps({"form": "repair", "changes": [change], "policies": []}))
    suggestion = read(google.address)
    assert suggestion.form == "repair"
    assert suggestion.changes[0].value == "2026-12-26"

    sent = google.received
    assert sent["model"] == "a-model"
    assert sent["store"] is False  # Google must not keep the conversation
    assert sent["system_instruction"] == instructions(PROFILE)
    assert sent["response_format"]["schema"]["required"] == ["form", "changes", "policies"]

    google.answer_with('{"form": "none", "changes": []}')
    assert read(google.address).form is None


@pytest.mark.parametrize(
    ("status", "error", "message", "wait"),
    [
        (429, {"details": [{"retryDelay": "21s"}]}, "reached its limit", 21),
        (429, {}, "reached its limit", 30),
        (403, {}, "refuses our key", 0),
        (500, {}, "isn't answering", 0),
    ],
)
def test_explains_a_refusal(
    google: PretendGoogle, status: int, error: dict[str, Any], message: str, wait: float
) -> None:
    google.status, google.reply = status, {"error": {"code": status, "message": "No", **error}}
    with pytest.raises(AiError, match=message) as caught:
        read(google.address)
    assert caught.value.wait_seconds == wait


@pytest.mark.parametrize(
    "nonsense", ["", "Sure! Here is", '{"form": "pizza", "changes": []}', "[]"]
)
def test_an_unusable_answer_is_not_repeated_in_the_log(
    google: PretendGoogle, nonsense: str
) -> None:
    google.answer_with(nonsense)
    with pytest.raises(AiError, match="isn't answering") as caught:
        read(google.address)
    assert caught.value.cause == "unusable answer, status completed"


def test_nobody_answers_at_all() -> None:
    with pytest.raises(AiError, match="isn't answering"):
        read("http://127.0.0.1:1")


# ---------- The question ----------


def sunita(settings: Settings) -> Customer:
    customer = ask(lambda directory: directory.get(1))
    assert customer is not None
    return customer


def test_private_details_are_not_sent(settings: Settings) -> None:
    text = question(Reading(TODAY, sunita(settings), SAID, None, PROFILE))
    assert "HA1001 Mixer grinder 750 W (shipped" in text
    for private in ("Sunita", "Rao", "9000", "Pune", "example.com"):
        assert private not in text


def test_the_question_has_what_the_ai_needs(settings: Settings) -> None:
    text = question(Reading(TODAY, sunita(settings), SAID, None, PROFILE))
    assert "Wednesday 2026-12-23 (today)" in text
    assert "Saturday 2026-12-26" in text  # so the AI can look it up
    assert "Support person: Kaunsa din?\nCustomer: Saturday" in text
    assert "leave the product out" in question(Reading(TODAY, None, SAID, None, PROFILE))
    # Every field and every choice is explained.
    assert "  - solution: What the customer wants for it (one of: refund, replacement)" in (
        instructions(PROFILE)
    )


def test_sums_up_a_call_without_sending_private_details(google: PretendGoogle) -> None:
    fields = [{"field": "summary", "quote": "", "value": "She wants a visit."}]
    google.answer_with(json.dumps({"fields": fields}))

    async def start() -> list[Change]:
        reader = GeminiReader("a-key", "a-model", google.address)
        try:
            return await reader.sum_up(Reading(TODAY, None, SAID, None, PROFILE))
        finally:
            await reader.close()

    assert asyncio.run(start())[0].value == "She wants a visit."
    sent = google.received
    assert sent["store"] is False
    assert sent["system_instruction"] == writer.instructions(PROFILE)
    assert "Customer: Saturday" in sent["input"]
    google.answer_with('{"something": "else"}')
    with pytest.raises(AiError):
        asyncio.run(start())
