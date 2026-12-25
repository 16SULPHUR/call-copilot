"""Talks to HubSpot: sends one request, returns the answer.

The counterpart of shopify/client.py. HubSpot's web API is the classic kind: every sort of record
has its own address, and the method says what to do. GET reads, POST adds, PATCH changes.
"""

import asyncio
import logging
import re
from typing import Any

import httpx2

from call_copilot.config import Settings
from call_copilot.directory import CompanyDownError, KeysRefusedError

log = logging.getLogger(__name__)

ADDRESS = "https://api.hubapi.com"
TIMEOUT_SECONDS = 5  # someone is waiting on the phone, so give up early
TRIES = 3
WAIT_SECONDS = 1.0  # after too many requests, and twice that the second time

NO_ANSWER = "HubSpot isn't responding. Try again in a moment."
REFUSED = "HubSpot didn't accept this. The backend's window shows what kind of problem it was."
KEY_REFUSED = "HubSpot refuses our key. An admin can enter a new one under Connections."
NOT_ALLOWED = "Our HubSpot key may not do this. Connections lists the permissions it needs."


def connect(settings: Settings) -> "HubSpotClient | None":
    """None when there is no key. Then our own help desk is used."""
    key = settings.hubspot_key.get_secret_value() if settings.hubspot_key else ""
    return HubSpotClient(key) if key else None


class RefusedError(CompanyDownError):
    """HubSpot understood us and said no, for example because the record exists already."""


class HubSpotClient:
    def __init__(self, key: str, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        """`transport` carries the messages. None means the internet; tests use a stand-in."""
        self._http = httpx2.AsyncClient(
            base_url=ADDRESS,
            timeout=TIMEOUT_SECONDS,
            transport=transport,
            headers={"Authorization": f"Bearer {key}"},
        )

    async def get(self, path: str, **query: str) -> dict[str, Any] | None:
        """None if there is no such record."""
        return await self._send("GET", path, params=query)

    async def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        answer = await self._send("POST", path, json=body)
        if answer is None:
            raise CompanyDownError(NO_ANSWER)
        return answer

    async def patch(self, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
        """None if there is no such record."""
        return await self._send("PATCH", path, json=body)

    async def close(self) -> None:
        await self._http.aclose()

    async def _send(self, method: str, path: str, **content: Any) -> dict[str, Any] | None:
        for attempt in range(1, TRIES + 1):
            try:
                reply = await self._http.request(method, path, **content)
            except httpx2.HTTPError as error:  # no connection, or no answer in time
                log.error("HubSpot can't be reached: %s", type(error).__name__)
                raise CompanyDownError(NO_ANSWER) from None
            if reply.status_code == 429 and attempt < TRIES:  # too many at once, so wait a little
                await asyncio.sleep(attempt * WAIT_SECONDS)
                continue
            break
        if reply.status_code == 404:
            return None
        if reply.is_success:
            try:
                answer: dict[str, Any] = reply.json()
                return answer
            except ValueError:
                pass  # a web page instead of data, for example during maintenance
        # Only the status. HubSpot's explanation repeats what we sent, such as a phone number.
        log.error("HubSpot answered %s with status %s", method, reply.status_code)
        match reply.status_code:
            case 401:
                raise KeysRefusedError(KEY_REFUSED)
            case 403:
                if missing := _missing_permissions(reply):
                    log.error("The HubSpot key also needs one of: %s", ", ".join(missing))
                raise CompanyDownError(NOT_ALLOWED)
            case 400 | 409:
                if kind := _kind_of_problem(reply):
                    log.error("HubSpot's name for the problem: %s", kind)
                raise RefusedError(REFUSED)
        raise CompanyDownError(NO_ANSWER)


def _kind_of_problem(reply: httpx2.Response) -> str:
    """HubSpot's own short name for it, such as "PropertyValidationError.INVALID_DATE". The names
    never contain anything about a customer, and they can be looked up."""
    names = re.findall(r'"(?:category|subCategory|code)":\s*"([A-Za-z_.]+)"', reply.text)
    return ", ".join(sorted(set(names)))


def _missing_permissions(reply: httpx2.Response) -> list[str]:
    """HubSpot says which permission it wants. Only things that look like the name of one are used,
    because the rest of the answer may repeat what we sent."""
    return sorted(set(re.findall(r'"((?:crm|tickets|sales)[a-z_.-]*)"', reply.text)))
