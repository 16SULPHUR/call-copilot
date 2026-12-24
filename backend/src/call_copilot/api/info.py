"""Two small addresses: "are you well?" and "what is this app?"."""

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text

from call_copilot.config import Settings
from call_copilot.database import Database


class Health(BaseModel):
    status: str


class AppInfo(BaseModel):
    company_name: str
    sandbox: bool  # the frontend shows the simulated phone only when this is true
    can_talk: bool  # whether Gemini can play a customer, so that you can answer yourself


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
    return AppInfo(
        company_name=settings.company_name,
        sandbox=settings.is_sandbox,
        can_talk=request.app.state.can_talk,
    )
