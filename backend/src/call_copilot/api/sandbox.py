"""The simulated phone. These addresses exist only in the sandbox (see app.py).

With a real phone line, the phone company would tell us about a call, and that code would call
`calls.ring` just like this does. Nothing after that point would know the difference.
"""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from call_copilot.api.calls import Calls
from call_copilot.calls.service import Call
from call_copilot.sandbox.demo_data import SAMPLE_CALLERS, SampleCaller

router = APIRouter(prefix="/api/sandbox")


class IncomingCall(BaseModel):
    phone: str | None = Field(max_length=32)


@router.get("/callers")
async def sample_callers() -> list[SampleCaller]:
    return SAMPLE_CALLERS


@router.post("/calls")
async def ring(body: IncomingCall, calls: Calls) -> Call:
    return await calls.ring(body.phone)
