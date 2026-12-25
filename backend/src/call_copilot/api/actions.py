"""The buttons that do something in the company's own system."""

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from call_copilot.api.signed_in import TheirDesk
from call_copilot.calls.view import Call

router = APIRouter(prefix="/api/calls/{call_id}/actions")


class ConfirmedAction(BaseModel):
    """Sent after the second click. What it does is in the company's settings, not in here."""

    name: str = Field(max_length=40)
    order_number: str = Field(min_length=1, max_length=40)


@router.post("")
async def do(call_id: UUID, body: ConfirmedAction, desk: TheirDesk) -> Call:
    return await desk.actions.do(call_id, body.name, body.order_number)
