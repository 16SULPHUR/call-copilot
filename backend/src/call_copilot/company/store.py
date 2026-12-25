"""Where a company's profile is kept, and how it is changed."""

import logging
import time
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import update

from call_copilot.company.profile import Profile
from call_copilot.database import Database
from call_copilot.errors import BadValueError, ConflictError
from call_copilot.people.tables import WorkspaceRow

log = logging.getLogger(__name__)

LOOK_AGAIN = 30  # seconds


class Saved(BaseModel):
    profile: Profile
    version: int  # goes up with every change
    own: bool  # False: nobody has changed anything, so this is the standard one


class Company:
    """One company's profile, for everything that works for this company."""

    def __init__(
        self, database: Database, workspace_id: int, standard: Callable[[str], Profile]
    ) -> None:
        """`standard` gives the profile that a sample company starts with."""
        self._database = database
        self._workspace = workspace_id
        self._standard = standard
        self._known: Saved | None = None
        self._looked = 0.0

    async def profile(self) -> Profile:
        """Needed for every spoken line, so it is remembered for a moment.

        A change made here is seen at once. If the backend ever runs more than once, for more users,
        the others see it after half a minute.
        """
        if self._known is None or time.monotonic() - self._looked > LOOK_AGAIN:
            await self.saved()
        assert self._known  # noqa: S101
        return self._known.profile

    async def saved(self) -> Saved:
        async with self._database.session() as session:
            row = await session.get_one(WorkspaceRow, self._workspace)
        standard = self._standard(row.company)
        profile = standard
        if row.profile is not None:
            try:
                profile = Profile.model_validate(row.profile)
            except ValidationError:
                # A newer version of this program may ask for more than an old profile has. Taking
                # calls with the standard forms is better than not taking calls at all.
                log.error("the profile of workspace %s doesn't fit any more", self._workspace)
        self._known = Saved(profile=profile, version=row.version, own=row.profile is not None)
        self._looked = time.monotonic()
        return self._known

    async def change(self, wanted: dict[str, Any] | None, version: int) -> Saved:
        """Replace the profile. None goes back to the standard one.

        `version` is what the person was looking at. If somebody else has saved in the meantime,
        their work would be lost without a word, so we refuse.
        """
        if wanted is not None:
            try:
                # Saved the way it came out of the checks, not the way it came in.
                wanted = Profile.model_validate(wanted).model_dump(mode="json")
            except ValidationError as error:
                raise BadValueError(explain(error)) from None
        change = (
            update(WorkspaceRow)
            .where(WorkspaceRow.id == self._workspace, WorkspaceRow.version == version)
            .values(profile=wanted, version=version + 1)
            .returning(WorkspaceRow.id)
        )
        async with self._database.begin() as session:
            if await session.scalar(change) is None:
                raise ConflictError("Somebody else has changed the settings. Load the page again.")
        log.info("the profile of workspace %s was changed", self._workspace)
        return await self.saved()


class Companies:
    """Hands out one `Company` per workspace, so that everybody in it sees a change at once."""

    def __init__(self, database: Database, standard: Callable[[str], Profile]) -> None:
        self._database = database
        self._standard = standard
        self._companies: dict[int, Company] = {}

    def of(self, workspace_id: int) -> Company:
        if workspace_id not in self._companies:
            company = Company(self._database, workspace_id, self._standard)
            self._companies[workspace_id] = company
        return self._companies[workspace_id]

    def forget(self, workspace_ids: set[int]) -> None:
        for workspace_id in workspace_ids:
            self._companies.pop(workspace_id, None)


def explain(error: ValidationError) -> str:
    """The first problem, for the person who filled in the settings page."""
    problem = error.errors()[0]
    text = problem["msg"].removeprefix("Value error, ")
    if problem["type"] == "value_error":
        return text  # our own words, which already say where
    where = [str(part).replace("_", " ") for part in problem["loc"] if isinstance(part, str)]
    return f"{' → '.join(where).capitalize()}: {text}."
