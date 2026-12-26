"""The Connections page: which store and which help desk the company works with.

For admins only. A visitor of the demo can change their own copy of the settings, but not this:
whoever connects something here makes our server send messages to it.
"""

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from call_copilot.api.signed_in import (
    Admin,
    NotAllowedError,
    SignedIn,
    TheirDesk,
    get_settings,
)
from call_copilot.connections.manager import Check, Connections, ConnectionsPage
from call_copilot.connections.previews import Checks, Preview, previews
from call_copilot.connections.tables import Kind
from call_copilot.desk import Desks

router = APIRouter(prefix="/api/connections")


class Typed(BaseModel):
    values: dict[str, str]  # by the name of the input


def get_connections(request: Request) -> Connections:
    return cast(Connections, request.app.state.connections)


def get_desks(request: Request) -> Desks:
    return cast(Desks, request.app.state.desks)


TheConnections = Annotated[Connections, Depends(get_connections)]
TheDesks = Annotated[Desks, Depends(get_desks)]


@router.get("")
async def read(admin: Admin, connections: TheConnections) -> ConnectionsPage:
    return await connections.page(admin.workspace_id)


@router.get("/previews")
async def show_previews(
    person: SignedIn, desk: TheirDesk, connections: TheConnections, request: Request
) -> list[Preview]:
    if not person.sees_everyone:  # an admin, or a visitor in their own demo
        raise NotAllowedError("Only an admin can see this.")
    checks = cast(Checks, request.app.state.checks)
    profile = await desk.company.profile()
    settings = get_settings(request)
    return await previews(person, desk.directory, profile, connections, checks, settings)


@router.post("/{service}")
async def connect(
    service: str, body: Typed, admin: Admin, connections: TheConnections, desks: TheDesks
) -> ConnectionsPage:
    await connections.connect(admin, service, body.values)
    await desks.clear(admin.workspace_id)
    return await connections.page(admin.workspace_id)


@router.post("/{kind}/check")
async def check(kind: Kind, admin: Admin, connections: TheConnections) -> Check:
    return await connections.check(admin.workspace_id, kind)


@router.post("/{kind}/disconnect")
async def disconnect(
    kind: Kind, admin: Admin, connections: TheConnections, desks: TheDesks
) -> ConnectionsPage:
    await connections.disconnect(admin, kind)
    await desks.clear(admin.workspace_id)
    return await connections.page(admin.workspace_id)
