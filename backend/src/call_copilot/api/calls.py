"""What the support person can do to a call, as web addresses, plus the live connection.

These functions stay thin on purpose. They turn a web request into a method call, and nothing more.
Every decision is in calls/service.py, where it can be understood without knowing about the web.
"""

import asyncio
import logging
from contextlib import suppress
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from call_copilot.api.signed_in import TRY_LATER, TheirDesk, desk_for
from call_copilot.calls.service import CallService
from call_copilot.calls.view import Call
from call_copilot.database import DATABASE_DOWN

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/calls")


def get_calls(desk: TheirDesk) -> CallService:
    return desk.calls


# Any function below with an argument of type `Calls` is handed the CallService by FastAPI: the one
# at the desk of whoever is signed in. A stranger is refused before the function even starts.
Calls = Annotated[CallService, Depends(get_calls)]


class ChosenCustomer(BaseModel):
    customer_id: int


class SpokenOrder(BaseModel):
    order_number: str = Field(min_length=3, max_length=40)


@router.post("/{call_id}/answer")
async def answer(call_id: UUID, calls: Calls) -> Call:
    return await calls.answer(call_id)


@router.post("/{call_id}/end")
async def end(call_id: UUID, calls: Calls) -> Call:
    return await calls.end(call_id)


@router.post("/{call_id}/customer")
async def choose_customer(call_id: UUID, body: ChosenCustomer, calls: Calls) -> Call:
    return await calls.choose_customer(call_id, body.customer_id)


@router.post("/{call_id}/order")
async def find_by_order(call_id: UUID, body: SpokenOrder, calls: Calls) -> Call:
    return await calls.find_by_order(call_id, body.order_number)


@router.websocket("/live")
async def live(socket: WebSocket) -> None:
    """A connection that stays open, so the backend can speak first.

    With an ordinary request the screen would have to keep asking "is anyone calling yet?". Here it
    connects once. It gets the call that is going on now (or null), then every change to it.
    """
    async with desk_for(socket) as desk:
        if desk is None:
            return
        # Listen first, then look up the current call. The other way round, a change that happened
        # in between would be missed.
        with desk.updates.subscribe() as queue:
            await _send_updates(socket, desk.calls, queue)


async def _send_updates(socket: WebSocket, calls: CallService, queue: asyncio.Queue[Call]) -> None:
    try:
        current = await calls.current()
    except DATABASE_DOWN as error:
        log.error("live connection closed, no database: %s", type(error).__name__)
        await socket.close(TRY_LATER)
        return
    await socket.send_text(current.model_dump_json() if current else "null")

    # From here two things happen at once: `forward` runs beside us and sends the news, while we
    # wait for the screen to leave. The screen never sends anything, so waiting to receive only
    # serves to notice that: it raises WebSocketDisconnect, which is normal and ends this block.
    forwarding = asyncio.create_task(forward(queue, socket))
    try:
        while True:
            await socket.receive_text()
    finally:
        forwarding.cancel()


async def forward(queue: asyncio.Queue[Call], socket: WebSocket) -> None:
    with suppress(WebSocketDisconnect):  # it left while we were sending; `live` notices too
        while True:
            call = await queue.get()
            await socket.send_text(call.model_dump_json())
