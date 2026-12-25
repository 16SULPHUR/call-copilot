"""Signing in, trying the demo, and signing out. The only addresses for people we don't know yet."""

from typing import cast

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from call_copilot.api.signed_in import COOKIE, Anyone, get_sessions, get_settings
from call_copilot.errors import NotFoundError
from call_copilot.people.sessions import TEAM_SESSION, NotSignedInError, Person
from call_copilot.people.tables import Role
from call_copilot.sandbox.visitors import STAY, Visitors

router = APIRouter(prefix="/api/session")


class SignIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class NewOwnPassword(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


class ChosenCompany(BaseModel):
    company: str = Field(max_length=40)  # one of the `samples` in api/info.py


class Me(BaseModel):
    """Whoever is signed in, for the screen."""

    id: int
    name: str
    email: str | None
    role: Role
    must_change_password: bool


@router.get("")
async def who_am_i(request: Request) -> Me | None:
    """The screen's first question. Being a stranger isn't an error here, so the answer is null."""
    try:
        person = await get_sessions(request).who(request.cookies.get(COOKIE))
    except NotSignedInError:
        return None
    return _me(person)


@router.post("")
async def sign_in(body: SignIn, request: Request, response: Response) -> Me:
    secret = await get_sessions(request).sign_in(body.email, body.password, _address(request))
    return await _start(request, response, secret)


@router.post("/demo")
async def try_the_demo(body: ChosenCompany, request: Request, response: Response) -> Me:
    visitors = cast(Visitors | None, request.app.state.visitors)
    if visitors is None:
        raise NotFoundError("There is no demo here.")
    return await _start(request, response, await visitors.welcome(_address(request), body.company))


@router.post("/password")
async def change_password(
    body: NewOwnPassword, person: Anyone, request: Request, response: Response
) -> Me:
    secret = await get_sessions(request).change_password(person, body.current, body.new)
    return await _start(request, response, secret)


@router.post("/end")
async def sign_out(request: Request, response: Response) -> None:
    if secret := request.cookies.get(COOKIE):
        await get_sessions(request).close(secret)
    response.delete_cookie(COOKIE, path="/api")


async def _start(request: Request, response: Response, secret: str) -> Me:
    """Put the secret into a cookie, which the browser then sends along by itself."""
    if old := request.cookies.get(COOKIE):
        await get_sessions(request).close(old)
    person = await get_sessions(request).who(secret)
    response.set_cookie(
        COOKIE,
        secret,
        max_age=int((STAY if person.is_visitor else TEAM_SESSION).total_seconds()),
        path="/api",
        # The page's own JavaScript can't read it. If someone ever managed to run their script in
        # our page, they still couldn't carry the secret away.
        httponly=True,
        # Not sent along when another website makes the request. See also api/security.py.
        samesite="lax",
        secure=get_settings(request).uses_https,
    )
    return _me(person)


def _me(person: Person) -> Me:
    return Me.model_validate(person, from_attributes=True)


def _address(request: Request) -> str:
    return request.client.host if request.client else "unknown"
