"""Finds out who is asking, before anything else happens.

Every address except the few in api/session.py and api/info.py needs somebody who is signed in. You
don't see that as an "if" at the top of each function. It is in the *types* of their arguments:
FastAPI sees that a function wants a `Desk`, runs `get_desk`, which needs a person, which needs a
valid cookie. Forgetting the check is hard this way, because without it there is nothing to work
with. A test also walks through all addresses and expects each one to say no to a stranger.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Annotated, cast

from fastapi import Depends, Request, WebSocket, WebSocketDisconnect
from starlette.requests import HTTPConnection

from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN
from call_copilot.desk import Desk, Desks
from call_copilot.people.sessions import NotSignedInError, Person, Sessions
from call_copilot.people.tables import Role

log = logging.getLogger(__name__)

COOKIE = "call_copilot"
CHECK_AGAIN = 30  # seconds
# Codes for closing a live connection. 1013 is in the standard, "try again later". From 4000 on, an
# app may choose its own. Ours looks like 401, the web's code for "not signed in".
TRY_LATER, SIGNED_OUT = 1013, 4401


class NotAllowedError(Exception):
    """Signed in, but this isn't for them. The message is shown to the person."""


def get_settings(connection: HTTPConnection) -> Settings:
    return cast(Settings, connection.app.state.settings)


def get_sessions(connection: HTTPConnection) -> Sessions:
    return cast(Sessions, connection.app.state.sessions)


async def get_anyone(request: Request) -> Person:
    """Also somebody who still has the temporary password from the admin."""
    return await get_sessions(request).who(request.cookies.get(COOKIE))


async def get_person(person: Annotated[Person, Depends(get_anyone)]) -> Person:
    # The screen asks for a new password by itself. This is for whoever goes around the screen: the
    # admin knows the temporary password, so until it is replaced nobody can say who did what.
    if person.must_change_password:
        raise NotAllowedError("Choose your own password first.")
    return person


async def get_admin(person: Annotated[Person, Depends(get_person)]) -> Person:
    if person.role is not Role.ADMIN:
        raise NotAllowedError("Only an admin can do this.")
    return person


async def get_desk(request: Request, person: Annotated[Person, Depends(get_person)]) -> Desk:
    return await cast(Desks, request.app.state.desks).of(person)


Anyone = Annotated[Person, Depends(get_anyone)]
SignedIn = Annotated[Person, Depends(get_person)]
Admin = Annotated[Person, Depends(get_admin)]
TheirDesk = Annotated[Desk, Depends(get_desk)]


@asynccontextmanager
async def desk_for(socket: WebSocket) -> AsyncIterator[Desk | None]:
    """The same for a live connection. Gives None, and closes the connection, if the answer is no.

    A web reply such as 401 isn't possible here. And a browser only tells the page *why* it was
    refused if the connection was accepted first. So we accept, and close with a code.
    """
    sessions, secret = get_sessions(socket), socket.cookies.get(COOKIE)
    try:
        await socket.accept()
    except OSError:
        yield None  # the page was closed or refreshed before we could even answer
        return
    try:
        person = await sessions.who(secret)
    except NotSignedInError:
        await socket.close(SIGNED_OUT)
        yield None
        return
    except DATABASE_DOWN as error:
        log.error("live connection closed, no database: %s", type(error).__name__)
        await socket.close(TRY_LATER)  # the page keeps trying by itself
        yield None
        return
    if person.must_change_password:
        await socket.close(SIGNED_OUT)
        yield None
        return

    try:
        desk = await cast(Desks, socket.app.state.desks).of(person)
    except DATABASE_DOWN as error:  # or the company's system can't be used, which is one as well
        log.error("live connection closed, no desk: %s", type(error).__name__)
        await socket.close(TRY_LATER)
        yield None
        return
    checking = asyncio.create_task(_keep_checking(socket, sessions, secret, desk))
    try:
        with desk.in_use(), suppress(WebSocketDisconnect):
            yield desk
    finally:
        checking.cancel()


async def _keep_checking(
    socket: WebSocket, sessions: Sessions, secret: str | None, desk: Desk
) -> None:
    """A connection can stay open for days. Whoever is switched off must not keep listening."""
    while True:
        with suppress(TimeoutError):
            await asyncio.wait_for(desk.cleared.wait(), CHECK_AGAIN)
            # An admin has connected another system. The page comes back by itself, to a new desk.
            with suppress(RuntimeError, WebSocketDisconnect):
                await socket.close(TRY_LATER)
            return
        try:
            await sessions.who(secret)
        except NotSignedInError:
            with suppress(RuntimeError, WebSocketDisconnect):  # it may be closing already
                await socket.close(SIGNED_OUT)
            return
        except DATABASE_DOWN:
            continue  # nobody is thrown out because of a short problem on our side
