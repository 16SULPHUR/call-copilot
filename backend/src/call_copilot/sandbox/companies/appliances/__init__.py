"""A shop for home appliances, with its own technicians."""

from call_copilot.sandbox.companies.appliances.calls import CALLS, VOICES
from call_copilot.sandbox.companies.appliances.past import PAST_CALLS
from call_copilot.sandbox.companies.appliances.people import CALLERS, people
from call_copilot.sandbox.companies.appliances.profile import PROFILE
from call_copilot.sandbox.companies.appliances.roles import ROLES
from call_copilot.sandbox.samples import SampleCompany

APPLIANCES = SampleCompany(
    key="appliances",
    profile=PROFILE,
    callers=CALLERS,
    calls=CALLS,
    voices=VOICES,
    roles=ROLES,
    people=people,
    past_calls=PAST_CALLS,
)
