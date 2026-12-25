"""What the pages beside the call need: home, history and customers. Thin, like api/calls.py."""

import logging
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime, BaseModel

from call_copilot.api.signed_in import SignedIn, TheirDesk, get_settings
from call_copilot.calls.history import History, OpenedCall, PastCall, PastCalls
from call_copilot.calls.reasons import Reason, likely_reasons
from call_copilot.company.words import present
from call_copilot.database import Database
from call_copilot.directory import Customer, CustomerMatch
from call_copilot.errors import NotFoundError
from call_copilot.overview import Overview, overview

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

Search = Annotated[str, Query(max_length=100)]


def get_history(request: Request) -> History:
    return cast(History, request.app.state.history)


TheHistory = Annotated[History, Depends(get_history)]


class CustomerPage(BaseModel):
    customer: Customer
    likely_reasons: list[Reason]
    calls: list[PastCall]


class Done(BaseModel):
    done: bool  # False takes it back, for a click by mistake


@router.get("/overview")
async def home(person: SignedIn, desk: TheirDesk, request: Request) -> Overview:
    database = cast(Database, request.app.state.database)
    return await overview(
        person, database, desk.directory, await desk.company.profile(), get_settings(request)
    )


@router.get("/history")
async def past_calls(
    person: SignedIn,
    history: TheHistory,
    search: Search = "",
    before: AwareDatetime | None = None,
) -> PastCalls:
    return await history.find(person, search, before)


@router.get("/history/{call_id}")
async def past_call(
    call_id: UUID, person: SignedIn, desk: TheirDesk, history: TheHistory
) -> OpenedCall:
    return await history.open(person, desk.directory, await desk.company.profile(), call_id)


@router.get("/customers")
async def search_customers(desk: TheirDesk, search: Search = "") -> list[CustomerMatch]:
    return await desk.directory.search(search)


@router.get("/customers/{customer_id}")
async def customer(
    customer_id: int, person: SignedIn, desk: TheirDesk, history: TheHistory, request: Request
) -> CustomerPage:
    found = await desk.directory.get(customer_id)
    if found is None:
        raise NotFoundError("This customer doesn't exist.")
    # Nobody is on the phone, so it should be possible to find out later who looked, and at whom.
    log.info("person %s opened customer %s", person.id, customer_id)
    calls = await history.find(person, "", None, customer_id)
    profile, today = await desk.company.profile(), get_settings(request).today()
    return CustomerPage(
        customer=present(found, profile, today),
        likely_reasons=likely_reasons(found, profile, today),
        calls=calls.calls,
    )


@router.post("/requests/{reference}/done")
async def finish_request(reference: str, body: Done, desk: TheirDesk) -> None:
    if not await desk.directory.close_request(reference, body.done):
        raise NotFoundError("There is no such request.")


@router.post("/promises/{contact_id}/done")
async def finish_promise(contact_id: int, body: Done, desk: TheirDesk, request: Request) -> None:
    kept_on = get_settings(request).today() if body.done else None
    if not await desk.directory.keep_promise(contact_id, kept_on):
        raise NotFoundError("There is no such promise.")
