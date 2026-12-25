"""An internet provider. It has connections instead of orders, and faults instead of returns."""

from call_copilot.sandbox.companies.internet.calls import CALLS, VOICES
from call_copilot.sandbox.companies.internet.past import PAST_CALLS
from call_copilot.sandbox.companies.internet.people import CALLERS, people
from call_copilot.sandbox.companies.internet.profile import PROFILE
from call_copilot.sandbox.companies.internet.roles import ROLES
from call_copilot.sandbox.samples import SampleCompany

INTERNET = SampleCompany(
    key="internet",
    profile=PROFILE,
    callers=CALLERS,
    calls=CALLS,
    voices=VOICES,
    roles=ROLES,
    people=people,
    past_calls=PAST_CALLS,
)
