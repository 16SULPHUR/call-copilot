"""Asks Google's Gemini to read a conversation. The only file that knows about Gemini.

To use another AI, write another class with the same methods, and choose it in app.py.
"""

import re
from collections.abc import Callable
from typing import Any, cast

from google import genai
from google.genai import types
from google.genai.interactions import Interaction

from call_copilot.forms.checks import Change, Suggestion
from call_copilot.forms.reader import (
    AiError,
    Reading,
    answer_shape,
    instructions,
    question,
    understand,
)
from call_copilot.wrapup import writer

TIMEOUT_SECONDS = 20
WAIT_WHEN_LIMITED = 30  # used if Gemini doesn't say how long to wait


class GeminiReader:
    """Has every method of `FormReader`, so it can be used wherever one is expected."""

    def __init__(self, key: str, model: str, address: str | None = None) -> None:
        self._model = model
        # `aio` is the half of the client that doesn't block the backend while it waits.
        self._client = genai.Client(
            api_key=key,
            http_options=types.HttpOptions(
                base_url=address,  # None means Google. The tests put a stand-in here.
                timeout=TIMEOUT_SECONDS * 1000,
                # Normally the library repeats a failed question by itself. By then people have said
                # more, so filler.py asks again with the newest conversation instead.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        ).aio

    async def read(self, reading: Reading) -> Suggestion:
        return await self._ask(
            instructions(reading.profile),
            question(reading),
            answer_shape(reading.profile),
            lambda answer: understand(answer, reading.profile),
        )

    async def sum_up(self, reading: Reading) -> list[Change]:
        return await self._ask(
            writer.instructions(reading.profile),
            writer.question(reading),
            writer.answer_shape(reading.profile),
            writer.understand,
        )

    async def _ask[Answer](
        self,
        instructions: str,
        question: str,
        shape: dict[str, Any],
        understand: Callable[[str], Answer],
    ) -> Answer:
        try:
            reply = await self._client.interactions.create(
                model=self._model,
                system_instruction=instructions,
                input=question,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": shape,
                },
                generation_config={"thinking_level": "low"},
                store=False,  # otherwise Google keeps the conversation, to continue it later
            )
        # The library's own error types for this call are private, so we can't name them here. What
        # they have in common is the status code, or no code when nothing came back at all.
        except Exception as error:
            raise _explain(error) from error
        answer = cast(Interaction, reply)  # the other possible type is for answers sent in pieces
        try:
            return understand(answer.output_text or "")
        except ValueError:
            # Rare: the answer was cut off, or Gemini refused to give one. Don't log the text, since
            # it can contain what people said.
            raise AiError(NOT_ANSWERING, f"unusable answer, status {answer.status}") from None

    async def close(self) -> None:
        await self._client.aclose()


NOT_ANSWERING = "The AI isn't answering, so fill things in yourself for now. It keeps trying."


def _explain(error: Exception) -> AiError:
    code = getattr(error, "status_code", None)
    cause = f"{type(error).__name__} {code or ''}".strip()
    if code == 429:
        # Google's advice looks like "retryDelay": "21s".
        advice = re.search(r"retryDelay\W+(\d+)", str(error))
        wait = float(advice[1]) if advice else WAIT_WHEN_LIMITED
        message = "The AI has reached its limit, so fill things in yourself for now."
        return AiError(message, cause, wait)
    if code in (400, 401, 403, 404):
        message = "Gemini refuses our key or model. Check both in backend/.env, then restart."
        return AiError(message, cause)
    return AiError(NOT_ANSWERING, cause)
