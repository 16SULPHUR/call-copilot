"""The simulated phone. These addresses exist only in the sandbox (see app.py).

With a real phone line, the phone company would tell us about a call, and that code would call
`calls.ring` just like this does. Nothing after that point would know the difference.
"""

import asyncio
from contextlib import suppress

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from call_copilot.api.signed_in import SignedIn, TheirDesk, desk_for
from call_copilot.calls.view import Call
from call_copilot.errors import ConflictError
from call_copilot.sandbox.companies import COMPANIES
from call_copilot.sandbox.samples import SampleCaller

router = APIRouter(prefix="/api/sandbox")


class SampleCallers(BaseModel):
    callers: list[SampleCaller]
    can_talk: bool  # whether Gemini can play the customer, so that you can answer yourself


class IncomingCall(BaseModel):
    phone: str | None = Field(max_length=32)
    live: bool = False  # you talk yourself, and Gemini plays the customer


@router.get("/callers")
async def sample_callers(person: SignedIn, desk: TheirDesk) -> SampleCallers:
    return SampleCallers(callers=COMPANIES[person.company].callers, can_talk=desk.can_talk)


@router.post("/calls")
async def ring(body: IncomingCall, desk: TheirDesk) -> Call:
    if body.live and not desk.can_talk:
        raise ConflictError("Talking yourself needs an account and a Gemini key.")
    call = await desk.calls.ring(body.phone)
    if body.live:
        desk.phone_line.live_call = call.id
    return call


@router.websocket("/line")
async def line(socket: WebSocket) -> None:
    """The sound of the call. It works like `live` in api/calls.py, but carries samples."""
    async with desk_for(socket) as desk:
        if desk is None:
            return
        with desk.phone_line.connect() as loudspeaker:
            sending = asyncio.create_task(_send_sound(loudspeaker, socket))
            try:
                while True:
                    desk.phone_line.hear(await socket.receive_bytes())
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
