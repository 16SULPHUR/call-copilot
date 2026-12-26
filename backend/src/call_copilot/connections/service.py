"""What a system has to offer so that a company can connect it.

Each has a file connection.py, which describes it: what people read on the Connections page, which
keys it needs, how to try them, and how to work with them. The page is drawn from this description,
so a new system needs no change in the frontend. See connections/choices.py for the list.
"""

import re
from abc import ABC, abstractmethod
from typing import ClassVar

from pydantic import BaseModel

from call_copilot.company.profile import Profile
from call_copilot.connections.safe import Keys
from call_copilot.connections.tables import Kind
from call_copilot.directory import CompanyDirectory, HelpDesk, RequestStatus
from call_copilot.errors import BadValueError


class Input(BaseModel):
    """One field for the admin to fill in."""

    name: str
    label: str
    hint: str = ""  # an example, or where to find it
    secret: bool = False  # hidden while you type, like a password
    options: dict[str, str] = {}  # what is stored, and what people read


class Connected(BaseModel):
    account: str  # what the service calls the account, so that you can see it is the right one
    keys: Keys


class Link(ABC):
    """An open connection to somebody's account."""

    @abstractmethod
    async def account(self) -> str:
        """The account's name. It also tries what we need, and raises CompanyDownError if it can't
        be done. The message then says why."""

    @abstractmethod
    async def close(self) -> None: ...


class StoreLink(Link):
    @abstractmethod
    def directory(self, help_desk: HelpDesk) -> CompanyDirectory:
        """The store's customers, together with what this help desk knows about them."""


class HelpDeskLink(Link):
    help_desk: HelpDesk


class Service(ABC):
    key: ClassVar[str]
    kind: ClassVar[Kind]
    name: ClassVar[str]
    about: ClassVar[str]
    address: ClassVar[str]  # where to begin
    steps: ClassVar[tuple[str, ...]]
    allow: ClassVar[str]  # what the key has to be allowed to do, ready to copy
    inputs: ClassVar[tuple[Input, ...]]
    # What to tell a company that `fits` says no to.
    not_for_you: ClassVar[str] = ""
    # Its own words for a status, where they differ from ours. Only for the previews.
    statuses: ClassVar[dict[RequestStatus, str]] = {}

    def fits(self, profile: Profile) -> bool:
        """Whether a company like this could use it."""
        return True

    @abstractmethod
    async def connect(self, typed: Keys) -> Connected:
        """Try what the admin has typed, and prepare the account. What it returns can be saved."""

    @abstractmethod
    def open(self, keys: Keys, workspace_id: int) -> Link:
        """Asks nothing yet, so it always works."""

    def read(self, typed: Keys) -> Keys:
        """What the admin typed, without the spaces that come along when you copy something."""
        clean: Keys = {}
        for its in self.inputs:
            value = typed.get(its.name, "").strip()
            if not value:
                raise BadValueError(f"Fill in: {its.label}.")
            # They travel in places where a line break or an accent could do harm.
            if len(value) > 500 or not re.fullmatch(r"[!-~]+", value):
                raise BadValueError(f"{its.label}: this can't be right. Copy it once more.")
            if its.options and value not in its.options:
                raise BadValueError(f"{its.label}: choose one from the list.")
            clean[its.name] = value
        return clean
