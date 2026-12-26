"""Lets a company connect its Shopify store on the Connections page."""

import re

import httpx2

from call_copilot.company.profile import Profile
from call_copilot.config import Settings
from call_copilot.connections.safe import Keys
from call_copilot.connections.service import Connected, Input, Service, StoreLink
from call_copilot.connections.tables import Kind
from call_copilot.directory import CompanyDirectory, HelpDesk
from call_copilot.errors import BadValueError
from call_copilot.shopify.client import ShopifyClient
from call_copilot.shopify.directory import STATES, ShopifyDirectory

# Also looks at one customer and one order, because an app may be allowed to do less than we need.
WHICH_SHOP = """
query WhichShop {
  shop { name }
  customers(first: 1) { nodes { id } }
  orders(first: 1) { nodes { id } }
}"""


class ShopifyLink(StoreLink):
    def __init__(self, shop: ShopifyClient, settings: Settings) -> None:
        self.shop = shop
        self._settings = settings

    def directory(self, help_desk: HelpDesk) -> CompanyDirectory:
        return ShopifyDirectory(self.shop, help_desk, self._settings)

    async def account(self) -> str:
        return str((await self.shop.ask(WHICH_SHOP))["shop"]["name"])

    async def close(self) -> None:
        await self.shop.close()


class ShopifyService(Service):
    key = "shopify"
    kind = Kind.STORE
    name = "Shopify"
    about = "An online shop. Callers are found among its customers, with their orders."
    address = "https://dev.shopify.com/dashboard"
    steps = (
        "In Shopify's developer dashboard, create a development store and an app.",
        "Give the app the permissions below. Under Protected customer data, also select name, "
        "email, phone and address.",
        "Install the app in the store.",
        "Copy the client ID and the client secret from the app's Settings page.",
    )
    allow = "read_customers,write_customers,read_orders,write_orders,read_products,write_products"
    not_for_you = "Only for companies that sell and ship things, which yours doesn't."
    inputs = (
        Input(name="store", label="Store address", hint="your-store.myshopify.com"),
        Input(name="client_id", label="Client ID"),
        Input(name="client_secret", label="Client secret", secret=True),
    )

    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = settings
        self._transport = transport

    def fits(self, profile: Profile) -> bool:
        # An internet provider's connections are never "shipped", so a shop makes no sense there.
        return STATES <= {state.value for state in profile.things.states}

    async def connect(self, typed: Keys) -> Connected:
        # People copy it from the browser, with everything around it.
        store = re.sub(r"^https?://|/.*$", "", typed["store"].lower())
        # The keys are sent to this address, so it can only be one of Shopify's own.
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.myshopify\.com", store):
            raise BadValueError("The store address has to look like your-store.myshopify.com.")
        keys = {**typed, "store": store}
        link = self.open(keys, 0)
        try:
            return Connected(account=await link.account(), keys=keys)
        finally:
            await link.close()

    def open(self, keys: Keys, workspace_id: int) -> ShopifyLink:
        shop = ShopifyClient(
            keys["store"], keys["client_id"], keys["client_secret"], self._transport
        )
        return ShopifyLink(shop, self._settings)
