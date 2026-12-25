"""What the support person can do to the summary, as web addresses."""

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from call_copilot.api.forms import EditedField, Value
from call_copilot.calls.service import Call
from call_copilot.wrapup.service import SummaryService

router = APIRouter(prefix="/api/calls/{call_id}/summary")


def get_summaries(request: Request) -> SummaryService:
    return cast(SummaryService, request.app.state.summaries)


Summaries = Annotated[SummaryService, Depends(get_summaries)]


class FinishedSummary(BaseModel):
    values: dict[str, Value] = Field(max_length=20)


@router.post("/field")
async def edit_summary(call_id: UUID, body: EditedField, summaries: Summaries) -> Call:
    return await summaries.edit(call_id, body.name, body.value)


@router.post("/save")
async def save_summary(call_id: UUID, body: FinishedSummary, summaries: Summaries) -> Call:
    return await summaries.save(call_id, body.values)


@router.post("/skip")
async def skip_summary(call_id: UUID, summaries: Summaries) -> Call:
    return await summaries.skip(call_id)
