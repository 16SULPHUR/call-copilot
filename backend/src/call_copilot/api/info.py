"""Two small addresses: "are you well?" and "what is this app?"."""

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text

from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.people.team import Team
from call_copilot.sandbox.companies import COMPANIES


class Health(BaseModel):
    status: str


class SampleChoice(BaseModel):
    """A made-up company that a visitor can try."""

    key: str
    name: str
    about: str


class AppInfo(BaseModel):
    samples: list[SampleChoice]
    sandbox: bool  # the frontend shows the simulated phone only when this is true
    demo: bool  # whether anybody may look around without an account
    needs_admin: bool  # nobody can sign in yet. The sign-in page then explains what to do


router = APIRouter(prefix="/api")


@router.get("/health")
async def health(request: Request) -> Health:
    """For monitoring. Asks the database something trivial, since we are no use without it."""
    database: Database = request.app.state.database
    async with database.session() as session:
        await session.execute(text("SELECT 1"))
    return Health(status="ok")


@router.get("/info")
async def info(request: Request) -> AppInfo:
    settings: Settings = request.app.state.settings
    team: Team = request.app.state.team
    return AppInfo(
        samples=[
            SampleChoice(key=key, name=sample.profile.name, about=sample.profile.about)
            for key, sample in COMPANIES.items()
        ],
        sandbox=settings.is_sandbox,
        demo=settings.has_demo,
        # Online, strangers don't need to know this.
        needs_admin=settings.is_sandbox and not await team.has_admin(),
    )
