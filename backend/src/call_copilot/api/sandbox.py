"""The simulated phone. These addresses exist only in the sandbox (see app.py).

With a real phone line, the phone company would tell us about a call, and that code would call
`calls.ring` just like this does. Nothing after that point would know the difference.
"""

import asyncio
from contextlib import suppress

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from call_copilot.api.calls import Calls
from call_copilot.calls.service import Call, ConflictError
from call_copilot.sandbox.demo_data import SAMPLE_CALLERS, SampleCaller
from call_copilot.sandbox.line import PhoneLine

router = APIRouter(prefix="/api/sandbox")


class IncomingCall(BaseModel):
    phone: str | None = Field(max_length=32)
    live: bool = False  # you talk yourself, and Gemini plays the customer


@router.get("/callers")
async def sample_callers() -> list[SampleCaller]:
    return SAMPLE_CALLERS


@router.post("/calls")
async def ring(body: IncomingCall, calls: Calls, request: Request) -> Call:
    if body.live and not request.app.state.can_talk:
        raise ConflictError("Talking yourself needs a Gemini key. The README explains how.")
    call = await calls.ring(body.phone)
    if body.live:
        phone_line: PhoneLine = request.app.state.phone_line
        phone_line.live_call = call.id
    return call


@router.websocket("/line")
async def line(socket: WebSocket) -> None:
    """The sound of the call. It works like `live` in api/calls.py, but carries samples."""
    phone_line: PhoneLine = socket.app.state.phone_line
    with suppress(OSError, WebSocketDisconnect):
        await socket.accept()
        with phone_line.connect() as loudspeaker:
            sending = asyncio.create_task(_send_sound(loudspeaker, socket))
            try:
                while True:
                    phone_line.hear(await socket.receive_bytes())
            finally:
                sending.cancel()


async def _send_sound(loudspeaker: "asyncio.Queue[bytes | str]", socket: WebSocket) -> None:
    with suppress(WebSocketDisconnect):
        while True:
            sound = await loudspeaker.get()
            if isinstance(sound, bytes):
                await socket.send_bytes(sound)
            else:
                await socket.send_text(sound)
