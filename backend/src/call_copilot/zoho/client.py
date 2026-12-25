"""Talks to Zoho Desk: gets a pass, sends one request, returns the answer.

Zoho calls this "OAuth". There are four things that look alike:

  client ID and secret   say which app is asking. The admin makes them in Zoho's API console
  code                   works once and only for a few minutes. It proves that the admin agrees
  refresh token          what we get for the code. It lasts until somebody takes it back. We save it
  access token           what goes along with each request. It lasts an hour, then we get a new one

So the token that travels all the time is worthless after an hour.
"""

import asyncio
import logging
import re
import time
from typing import Any, NamedTuple

import httpx2

from call_copilot.directory import CompanyDownError, KeysRefusedError
from call_copilot.errors import BadValueError

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5  # someone is waiting on the phone, so give up early
TRIES = 3
WAIT_SECONDS = 1.0  # after too many requests, and twice that the second time
NEW_PASS_BEFORE = 300  # seconds before the old one runs out


class Place(NamedTuple):
    country: str
    accounts: str  # hands out the tokens
    desk: str


# Zoho keeps each account in one part of the world, and the others don't know it. The keys are only
# ever sent to one of these addresses.
PLACES = {
    "in": Place("India", "https://accounts.zoho.in", "https://desk.zoho.in"),
    "com": Place("United States", "https://accounts.zoho.com", "https://desk.zoho.com"),
    "eu": Place("Europe", "https://accounts.zoho.eu", "https://desk.zoho.eu"),
    "uk": Place("United Kingdom", "https://accounts.zoho.uk", "https://desk.zoho.uk"),
    "au": Place("Australia", "https://accounts.zoho.com.au", "https://desk.zoho.com.au"),
    "jp": Place("Japan", "https://accounts.zoho.jp", "https://desk.zoho.jp"),
    "ca": Place("Canada", "https://accounts.zohocloud.ca", "https://desk.zohocloud.ca"),
    "sa": Place("Saudi Arabia", "https://accounts.zoho.sa", "https://desk.zoho.sa"),
}

NO_ANSWER = "Zoho Desk isn't responding. Try again in a moment."
REFUSED = "Zoho Desk didn't accept this. The backend's window shows what kind of problem it was."
KEYS_REFUSED = "Zoho Desk refuses our keys. An admin can connect it again under Connections."
NOT_ALLOWED = "Our Zoho keys may not do this. Connections lists the permissions they need."
USED_UP = "The Zoho Desk account has used up its requests for now. A free one has only a few."

# Zoho's own names for a problem that new keys would solve.
KEY_PROBLEMS = {"INVALID_OAUTH", "UNAUTHORIZED"}


class RefusedError(CompanyDownError):
    """Zoho understood us and said no, for example because a field doesn't exist."""


class ZohoKeys(NamedTuple):
    place: str
    client_id: str
    client_secret: str
    refresh_token: str
    account: str = ""  # Zoho calls it orgId. Empty: we don't know it yet


async def trade_code(
    place: str,
    client_id: str,
    client_secret: str,
    code: str,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> str:
    """The refresh token for a code. A code works only once, even if something goes wrong later."""
    form = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
    }
    async with httpx2.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as http:
        answer = await _ask_for_token(http, place, form)
    match answer.get("error"):
        case None if "refresh_token" in answer:
            return str(answer["refresh_token"])
        case "invalid_code":
            raise BadValueError(
                "Zoho doesn't accept this code. It works once and only for a few minutes, so "
                "make a new one."
            )
        case "invalid_client_secret":
            raise BadValueError("Zoho doesn't accept the client secret. Copy it once more.")
        case "invalid_client":
            raise BadValueError(
                "Zoho doesn't know this client ID. Check it, and where your account is kept."
            )
    raise CompanyDownError(NO_ANSWER)


async def _ask_for_token(
    http: httpx2.AsyncClient, place: str, form: dict[str, str]
) -> dict[str, Any]:
    try:
        reply = await http.post(f"{PLACES[place].accounts}/oauth/v2/token", data=form)
        answer: dict[str, Any] = reply.json()
    except (httpx2.HTTPError, ValueError) as error:  # no answer, or a web page instead
        log.error("Zoho gives us no token: %s", type(error).__name__)
        raise CompanyDownError(NO_ANSWER) from None
    # Zoho says 200, which means "fine", even when it refuses. The answer itself has the truth.
    if problem := answer.get("error"):
        log.error("Zoho gives us no token: %s", _name(problem))
    return answer


class ZohoClient:
    def __init__(self, keys: ZohoKeys, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        """`transport` carries the messages. None means the internet; tests use a stand-in."""
        self._keys = keys
        self._http = httpx2.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport)
        self._address = f"{PLACES[keys.place].desk}/api/v1"
        self._pass: str | None = None
        self._pass_ends = 0.0
        self._getting_pass = asyncio.Lock()

    async def get(self, path: str, **query: str) -> dict[str, Any] | None:
        """None if there is no such record. A list with nothing in it is an empty answer."""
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
            headers = {"Authorization": f"Zoho-oauthtoken {await self._current_pass()}"}
            if self._keys.account:
                headers["orgId"] = self._keys.account
            try:
                reply = await self._http.request(
                    method, self._address + path, headers=headers, **content
                )
            except httpx2.HTTPError as error:  # no connection, or no answer in time
                log.error("Zoho can't be reached: %s", type(error).__name__)
                raise CompanyDownError(NO_ANSWER) from None
            problem = _problem(reply)
            if problem in KEY_PROBLEMS and attempt == 1:
                self._pass = None  # taken back early
                continue
            if problem == "TOO_MANY_REQUESTS" and attempt < TRIES:  # so wait a little
                await asyncio.sleep(attempt * WAIT_SECONDS)
                continue
            break
        if reply.status_code == 404:
            return None
        if reply.status_code == 204:  # "no content": Zoho's way to send an empty list
            return {}
        if reply.is_success:
            try:
                answer: dict[str, Any] = reply.json()
                return answer
            except ValueError:
                pass  # a web page instead of data, for example during maintenance
        # Only names. Zoho's explanation may repeat what we sent, such as a phone number.
        log.error("Zoho answered %s with status %s, %s", method, reply.status_code, problem)
        if problem in KEY_PROBLEMS:
            raise KeysRefusedError(KEYS_REFUSED)
        if problem == "THRESHOLD_EXCEEDED":
            raise CompanyDownError(USED_UP)
        match reply.status_code:
            case 401 | 403:
                raise CompanyDownError(NOT_ALLOWED)
            case 400 | 422:
                if names := re.findall(r'"fieldName":\s*"/?([A-Za-z_/]+)"', reply.text):
                    log.error("Zoho didn't like these fields: %s", ", ".join(sorted(set(names))))
                raise RefusedError(REFUSED)
        raise CompanyDownError(NO_ANSWER)

    async def _current_pass(self) -> str:
        # The lock: when two requests need a new one together, the second uses the first one's.
        async with self._getting_pass:
            if self._pass is None or time.monotonic() > self._pass_ends:
                form = {
                    "grant_type": "refresh_token",
                    "client_id": self._keys.client_id,
                    "client_secret": self._keys.client_secret,
                    "refresh_token": self._keys.refresh_token,
                }
                answer = await _ask_for_token(self._http, self._keys.place, form)
                if str(answer.get("error", "")).startswith("invalid_"):
                    raise KeysRefusedError(KEYS_REFUSED)
                if "access_token" not in answer:  # such as too many new ones in ten minutes
                    raise CompanyDownError(NO_ANSWER)
                self._pass = str(answer["access_token"])
                lasts = float(answer.get("expires_in", 3600))
                self._pass_ends = time.monotonic() + lasts - NEW_PASS_BEFORE
            return self._pass


def _problem(reply: httpx2.Response) -> str:
    """Zoho's short name for what went wrong, such as "INVALID_DATA"."""
    if reply.is_success:
        return ""
    try:
        return _name(reply.json().get("errorCode"))
    except (ValueError, AttributeError):
        return ""


def _name(text: object) -> str:
    """Only if it looks like a name, because it goes into the log."""
    return text if isinstance(text, str) and re.fullmatch(r"[A-Za-z_ ]{1,40}", text) else "unknown"
