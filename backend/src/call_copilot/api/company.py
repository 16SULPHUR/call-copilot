"""How this company works, for the screen, and the settings page that changes it."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from call_copilot.api.signed_in import NotAllowedError, SignedIn, TheirDesk
from call_copilot.company.profile import Profile
from call_copilot.company.store import Saved
from call_copilot.directory import TicketField
from call_copilot.people.sessions import Person

router = APIRouter(prefix="/api/company")


class CompanyPage(BaseModel):
    profile: Profile
    version: int
    own: bool  # False: this is the standard profile, and nobody has changed anything
    may_change: bool
    help_desk: str  # its name, such as "HubSpot"


class NewProfile(BaseModel):
    version: int  # what the person was looking at
    # Not `Profile`: a wrong one would be refused with an error in FastAPI's technical words. This
    # way company/store.py checks it and answers in sentences.
    profile: dict[str, Any]


class Reset(BaseModel):
    version: int


async def get_editor(person: SignedIn) -> Person:
    if not _may_change(person):
        raise NotAllowedError("Only an admin can do this.")
    return person


Editor = Annotated[Person, Depends(get_editor)]


def _may_change(person: Person) -> bool:
    # A visitor of the demo has a whole company to themselves, so they may try this as well.
    return person.sees_everyone


@router.get("")
async def read(person: SignedIn, desk: TheirDesk) -> CompanyPage:
    return _page(await desk.company.saved(), person, desk.directory.help_desk_name)


@router.post("")
async def change(body: NewProfile, person: Editor, desk: TheirDesk) -> CompanyPage:
    saved = await desk.company.change(body.profile, body.version)
    return _page(saved, person, desk.directory.help_desk_name)


@router.post("/reset")
async def reset(body: Reset, person: Editor, desk: TheirDesk) -> CompanyPage:
    saved = await desk.company.change(None, body.version)
    return _page(saved, person, desk.directory.help_desk_name)


@router.get("/ticket-fields")
async def ticket_fields(_: Editor, desk: TheirDesk) -> list[TicketField]:
    """The fields that the company's own help desk has, so a form can fill them in as well."""
    return await desk.directory.ticket_fields()


def _page(saved: Saved, person: Person, help_desk: str) -> CompanyPage:
    return CompanyPage(
        profile=saved.profile,
        version=saved.version,
        own=saved.own,
        may_change=_may_change(person),
        help_desk=help_desk,
    )
