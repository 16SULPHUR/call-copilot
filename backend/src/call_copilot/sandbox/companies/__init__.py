"""The sample companies. To add one, make a folder like the others and add it to the list below."""

from call_copilot.company.profile import Profile
from call_copilot.sandbox.companies.appliances import APPLIANCES
from call_copilot.sandbox.companies.internet import INTERNET
from call_copilot.sandbox.samples import SampleCompany

COMPANIES: dict[str, SampleCompany] = {company.key: company for company in (APPLIANCES, INTERNET)}


def standard_profile(key: str) -> Profile:
    """What a company works with until an admin changes something."""
    return COMPANIES[key].profile
