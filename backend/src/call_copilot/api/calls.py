"""What the support person can do to a call, as web addresses.

These functions stay thin on purpose. They turn a web request into a method call, and nothing more.
Every decision is in calls/service.py, where it can be understood without knowing about the web.
"""

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from starlette.requests import HTTPConnection

from call_copilot.calls.service import Call, CallService

router = APIRouter(prefix="/api/calls")


def get_calls(connection: HTTPConnection) -> CallService:
    return cast(CallService, connection.app.state.calls)


# Any function below with an argument of type `Calls` is handed the CallService by FastAPI.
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
