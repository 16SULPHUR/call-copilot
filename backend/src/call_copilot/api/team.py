"""Managing the team, as web addresses. For admins only."""

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from call_copilot.api.signed_in import Admin
from call_copilot.people.tables import Role
from call_copilot.people.team import Colleague, NewPassword, Team

router = APIRouter(prefix="/api/team")


def get_team(request: Request) -> Team:
    return cast(Team, request.app.state.team)


TheTeam = Annotated[Team, Depends(get_team)]


class NewColleague(BaseModel):
    name: str = Field(max_length=80)
    email: str = Field(max_length=254)
    role: Role


class ChangedColleague(BaseModel):
    role: Role
    active: bool


@router.get("")
async def list_team(admin: Admin, team: TheTeam) -> list[Colleague]:
    return await team.everyone(admin)


@router.post("")
async def add_colleague(body: NewColleague, admin: Admin, team: TheTeam) -> NewPassword:
    return await team.invite(admin, body.name, body.email, body.role)


@router.post("/{person_id}")
async def change_colleague(
    person_id: int, body: ChangedColleague, admin: Admin, team: TheTeam
) -> None:
    await team.change(admin, person_id, body.role, body.active)


@router.post("/{person_id}/password")
async def reset_password(person_id: int, admin: Admin, team: TheTeam) -> NewPassword:
    return await team.reset_password(admin, person_id)
