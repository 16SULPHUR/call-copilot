"""Lets a company connect its HubSpot account on the Connections page."""

from typing import ClassVar

import httpx2

from call_copilot.config import Settings
from call_copilot.connections.safe import Keys
from call_copilot.connections.service import Connected, HelpDeskLink, Input, Service
from call_copilot.connections.tables import Kind
from call_copilot.directory import RequestStatus
from call_copilot.hubspot.client import HubSpotClient
from call_copilot.hubspot.fields import prepare
from call_copilot.hubspot.helpdesk import HubSpotHelpDesk


class HubSpotLink(HelpDeskLink):
    def __init__(self, hub: HubSpotClient, settings: Settings, pipeline: str = "") -> None:
        self.hub = hub
        self.help_desk = HubSpotHelpDesk(hub, settings, pipeline)

    async def account(self) -> str:
        for kind in ("contacts", "tickets"):  # a key may be allowed to do less than we need
            await self.hub.get(f"/crm/v3/objects/{kind}", limit="1")
        about = await self.hub.get("/account-info/v3/details")
        return f"Account {about['portalId']}" if about else "HubSpot account"

    async def close(self) -> None:
        await self.hub.close()


class HubSpotService(Service):
    key = "hubspot"
    kind = Kind.HELP_DESK
    name = "HubSpot"
    about = "Forms become tickets, and summaries become calls. There is a free edition."
    address = "https://app.hubspot.com"
    steps = (
        "Create a free HubSpot account, or sign in.",
        "Open Development, then Keys and Service keys, and create a key.",
        "Give it the eight permissions below, and no others.",
        "Copy the key.",
    )
    allow = "\n".join(
        f"crm.{part}.{kind}.{what}"
        for part in ("objects", "schemas")
        for kind in ("contacts", "tickets")
        for what in ("read", "write")
    )
    inputs = (Input(name="key", label="Service key", secret=True),)
    # The steps of a new account.
    statuses: ClassVar[dict[RequestStatus, str]] = {
        RequestStatus.OPEN: "New",
        RequestStatus.IN_PROGRESS: "Waiting on us",
    }

    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = settings
        self._transport = transport

    async def connect(self, typed: Keys) -> Connected:
        link = self.open(typed, 0)
        try:
            account = await link.account()
            await prepare(link.hub)
            return Connected(account=account, keys=typed)
        finally:
            await link.close()

    def open(self, keys: Keys, workspace_id: int) -> HubSpotLink:
        return HubSpotLink(HubSpotClient(keys["key"], self._transport), self._settings)
