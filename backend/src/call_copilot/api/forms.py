"""What the support person can do to the form, as web addresses. Thin, like api/calls.py."""

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StringConstraints

from call_copilot.calls.service import Call
from call_copilot.directory import RequestKind
from call_copilot.forms.service import FormService

router = APIRouter(prefix="/api/calls/{call_id}/form")


def get_forms(request: Request) -> FormService:
    return cast(FormService, request.app.state.forms)


Forms = Annotated[FormService, Depends(get_forms)]
# Only a rough limit, so nobody can send megabytes. The real checks are in forms/checks.py.
Value = Annotated[str, StringConstraints(max_length=2000)]


class ChosenForm(BaseModel):
    kind: RequestKind


class EditedField(BaseModel):
    name: str = Field(max_length=40)
    value: Value | None


class ApprovedForm(BaseModel):
    kind: RequestKind
    values: dict[str, Value] = Field(max_length=20)


@router.post("")
async def choose(call_id: UUID, body: ChosenForm, forms: Forms) -> Call:
    return await forms.choose(call_id, body.kind)


@router.post("/field")
async def edit(call_id: UUID, body: EditedField, forms: Forms) -> Call:
    return await forms.edit(call_id, body.name, body.value)


@router.post("/approve")
async def approve(call_id: UUID, body: ApprovedForm, forms: Forms) -> Call:
    return await forms.approve(call_id, body.kind, body.values)


@router.post("/discard")
async def discard(call_id: UUID, forms: Forms) -> Call:
    return await forms.discard(call_id)
