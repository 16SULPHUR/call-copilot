"""Lets a company connect its Zoho Desk account on the Connections page."""

from typing import Any, ClassVar

import httpx2

from call_copilot.config import Settings
from call_copilot.connections.safe import Keys
from call_copilot.connections.service import Connected, HelpDeskLink, Input, Service
from call_copilot.connections.tables import Kind
from call_copilot.database import Database
from call_copilot.directory import RequestStatus
from call_copilot.errors import BadValueError
from call_copilot.sandbox.helpdesk import SandboxHelpDesk
from call_copilot.zoho.client import PLACES, ZohoClient, ZohoKeys, trade_code
from call_copilot.zoho.helpdesk import ZohoHelpDesk


class ZohoLink(HelpDeskLink):
    def __init__(self, zoho: ZohoClient, account: str, help_desk: ZohoHelpDesk) -> None:
        self._zoho = zoho
        self._account = account
        self.help_desk = help_desk

    async def account(self) -> str:
        for kind in ("contacts", "tickets"):  # the keys may be allowed to do less than we need
            await self._zoho.get(f"/{kind}", limit="1")
        about = await self._zoho.get(f"/organizations/{self._account}")
        return _name_of(about or {})

    async def close(self) -> None:
        await self._zoho.close()


class ZohoService(Service):
    key = "zoho"
    kind = Kind.HELP_DESK
    name = "Zoho Desk"
    about = "Forms become tickets. Free for up to 3 people. Summaries of calls stay in this app."
    address = "https://www.zoho.com/desk/"
    steps = (
        "Sign up for Zoho Desk, or sign in. Open it once, so that Zoho sets it up.",
        "Open api-console.zoho.in, or api-console.zoho.com outside India. Choose Self Client and "
        "Create.",
        "Copy the client ID and the client secret from the tab Client Secret.",
        "On the tab Generate Code, paste the permissions below, choose 10 minutes, and write any "
        "description. Click Create and choose your Zoho Desk.",
        "Zoho then shows the code. Copy it and click Connect here before the 10 minutes are over.",
    )
    allow = ",".join(
        f"Desk.{permission}"
        for permission in (
            "basic.READ",
            "organization.READ",
            "departments.READ",
            "fields.READ",
            "search.READ",
            "contacts.READ",
            "contacts.CREATE",
            "tickets.READ",
            "tickets.CREATE",
            "tickets.UPDATE",
        )
    )
    statuses: ClassVar[dict[RequestStatus, str]] = {RequestStatus.IN_PROGRESS: "On Hold"}
    inputs = (
        Input(
            name="place",
            label="Where your account is kept",
            hint="The end of the web address when you use Zoho, such as zoho.in",
            options={key: place.country for key, place in PLACES.items()},
        ),
        Input(name="client_id", label="Client ID", hint="Starts with 1000."),
        Input(name="client_secret", label="Client secret", secret=True),
        Input(
            name="code",
            label="Code",
            hint="Zoho shows it after you click Create. Works for a few minutes, and only once",
            secret=True,
        ),
    )

    def __init__(
        self,
        database: Database,
        settings: Settings,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._database = database
        self._settings = settings
        self._transport = transport

    async def connect(self, typed: Keys) -> Connected:
        place, client_id, client_secret = typed["place"], typed["client_id"], typed["client_secret"]
        # Easily done, because you copy one after the other. Zoho would only say "invalid code".
        if typed["code"] in (client_id, client_secret):
            raise BadValueError(
                "In the field Code, you have pasted the client ID or the client secret again. The "
                "code is another one. On the tab Generate Code, it appears after you click Create."
            )
        token = await trade_code(place, client_id, client_secret, typed["code"], self._transport)
        zoho = ZohoClient(ZohoKeys(place, client_id, client_secret, token), self._transport)
        try:
            account = _choose(await zoho.get("/accessibleOrganizations"))
        finally:
            await zoho.close()
        if account is None:
            raise BadValueError("This Zoho account has no Zoho Desk yet. Open Zoho Desk once.")
        # The code isn't saved. It is worth nothing any more.
        keys = {
            "place": place,
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": token,
            "account": str(account["id"]),
        }
        zoho = ZohoClient(_keys(keys), self._transport)
        try:
            department = _choose(await zoho.get("/departments", isEnabled="true"))
        finally:
            await zoho.close()
        if department is None:
            raise BadValueError("This Zoho Desk has no department for new tickets.")
        keys["department"] = str(department["id"])
        link = self.open(keys, 0)
        try:
            return Connected(account=await link.account(), keys=keys)
        finally:
            await link.close()

    def open(self, keys: Keys, workspace_id: int) -> ZohoLink:
        zoho = ZohoClient(_keys(keys), self._transport)
        calls = SandboxHelpDesk(self._database, workspace_id)
        desk = ZohoHelpDesk(
            zoho,
            calls,
            self._database,
            workspace_id,
            keys["account"],
            keys["department"],
            self._settings,
        )
        return ZohoLink(zoho, keys["account"], desk)


def _keys(keys: Keys) -> ZohoKeys:
    return ZohoKeys(
        keys["place"],
        keys["client_id"],
        keys["client_secret"],
        keys["refresh_token"],
        keys["account"],
    )


def _choose(answer: dict[str, Any] | None) -> dict[str, Any] | None:
    """The one that Zoho calls the default, or else the first. A free account has only one."""
    found: list[dict[str, Any]] = (answer or {}).get("data") or []
    return next((one for one in found if one.get("isDefault")), found[0] if found else None)


def _name_of(organization: dict[str, Any]) -> str:
    name = organization.get("companyName") or organization.get("portalName") or "Zoho Desk account"
    return str(name).strip()  # typed by a person, so there may be a space at the end
