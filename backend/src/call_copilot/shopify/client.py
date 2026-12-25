"""Talks to a Shopify store: signs in, asks a question, returns the answer.

Shopify's web API is GraphQL. That means there is one address for everything, and each question
lists exactly the details it wants back. We never receive more about a customer than we ask for.
"""

import asyncio
import logging
import time
from typing import Any

import httpx2

from call_copilot.config import Settings
from call_copilot.directory import CompanyDownError, KeysRefusedError

log = logging.getLogger(__name__)

# Shopify brings out a new version every three months, and supports each for a year. Naming one
# means a change on their side can't surprise us. We move on when we choose to.
API_VERSION = "2026-10"
# Someone is waiting on the phone, so give up early.
TIMEOUT_SECONDS = 5
SIGN_IN_AGAIN_BEFORE = 300  # seconds before the pass runs out

NO_ANSWER = "The Shopify store isn't responding. Try again in a moment."
KEYS_REFUSED = "The Shopify store refuses our keys. An admin can enter new ones under Connections."
NOT_ALLOWED = "The Shopify store doesn't let our app read this. Check what the app may access."


def connect(settings: Settings) -> "ShopifyClient | None":
    """None when no store is set up. Then the made-up company's own tables are used."""
    if not (
        settings.shopify_store and settings.shopify_client_id and settings.shopify_client_secret
    ):
        return None
    return ShopifyClient(
        settings.shopify_store,
        settings.shopify_client_id,
        settings.shopify_client_secret.get_secret_value(),
    )


class ShopifyClient:
    def __init__(
        self,
        store: str,
        client_id: str,
        client_secret: str,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        """`transport` carries the messages. None means the internet; tests use a stand-in."""
        self._http = httpx2.AsyncClient(
            base_url=f"https://{store}/admin/", timeout=TIMEOUT_SECONDS, transport=transport
        )
        self._keys = {"client_id": client_id, "client_secret": client_secret}
        self._pass: str | None = None
        self._pass_ends = 0.0
        self._signing_in = asyncio.Lock()

    async def ask(self, question: str, **values: Any) -> dict[str, Any]:
        """The answer to one GraphQL question, or CompanyDownError.

        Always hand over what a caller or person said as one of the `values`, never as part of the
        question's text. Otherwise somebody could change the question by what they type.
        """
        address = f"api/{API_VERSION}/graphql.json"
        for attempt in range(3):
            access = {"X-Shopify-Access-Token": await self._current_pass()}
            body = {"query": question, "variables": values}
            reply = await self._post(address, json=body, headers=access)
            if reply.status_code == 401 and attempt == 0:
                self._pass = None  # taken back early, for example after the keys were replaced
                continue
            answer = _content(reply)
            problems = [p.get("extensions", {}).get("code") for p in answer.get("errors", [])]
            if not problems:
                data: dict[str, Any] = answer["data"]
                return data
            if "THROTTLED" in problems and attempt < 2:  # too many at once, so wait a little
                await asyncio.sleep(attempt + 1)
                continue
            # Only the codes: Shopify's explanation repeats what we sent, such as a phone number.
            log.error("Shopify refused a question: %s", problems)
            raise CompanyDownError(NOT_ALLOWED if "ACCESS_DENIED" in problems else NO_ANSWER)
        raise CompanyDownError(NO_ANSWER)

    async def close(self) -> None:
        await self._http.aclose()

    async def _current_pass(self) -> str:
        """Our keys get us a pass that works for a day. Only the pass goes along with questions."""
        # The lock: when two questions need a new pass together, the second uses the first one's.
        async with self._signing_in:
            if self._pass is None or time.monotonic() > self._pass_ends:
                form = {**self._keys, "grant_type": "client_credentials"}
                reply = await self._post("oauth/access_token", data=form)
                if 400 <= reply.status_code < 429:
                    log.error("Shopify refused our keys: status %s", reply.status_code)
                    raise KeysRefusedError(KEYS_REFUSED)
                granted = _content(reply)
                self._pass = str(granted["access_token"])
                self._pass_ends = time.monotonic() + granted["expires_in"] - SIGN_IN_AGAIN_BEFORE
            return self._pass

    async def _post(self, address: str, **content: Any) -> httpx2.Response:
        try:
            return await self._http.post(address, **content)
        except httpx2.HTTPError as error:  # no connection, or no answer in time
            log.error("Shopify can't be reached: %s", type(error).__name__)
            raise CompanyDownError(NO_ANSWER) from None


def _content(reply: httpx2.Response) -> dict[str, Any]:
    if reply.status_code == 200:
        try:
            content: dict[str, Any] = reply.json()
            return content
        except ValueError:
            pass  # a web page instead of data, for example during maintenance
    log.error("Shopify answered with status %s", reply.status_code)
    raise CompanyDownError(NO_ANSWER)
