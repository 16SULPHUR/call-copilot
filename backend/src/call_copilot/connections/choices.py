"""Every system that a company can connect. A new shop or help desk is added to the list here."""

import httpx2
from pydantic import SecretStr

from call_copilot.company.store import Companies
from call_copilot.config import Settings
from call_copilot.connections.manager import Connections, FromSettings
from call_copilot.connections.safe import Safe
from call_copilot.connections.service import Service
from call_copilot.database import Database
from call_copilot.hubspot import client as hubspot
from call_copilot.hubspot.client import HubSpotClient
from call_copilot.hubspot.connection import HubSpotLink, HubSpotService
from call_copilot.sandbox.companies import standard_profile
from call_copilot.shopify import client as shopify
from call_copilot.shopify.client import ShopifyClient
from call_copilot.shopify.connection import ShopifyLink, ShopifyService
from call_copilot.zoho.connection import ZohoService


def connections(
    database: Database,
    settings: Settings,
    companies: Companies | None = None,
    *,
    shop: ShopifyClient | None = None,
    hub: HubSpotClient | None = None,
    internet: httpx2.AsyncBaseTransport | None = None,
) -> Connections:
    """`shop` and `hub` belong to the first team. Normally the settings decide whether there are
    any. `internet` carries the messages to all others. Tests use stand-ins for all three."""
    services: list[Service] = [
        ShopifyService(settings, internet),
        HubSpotService(settings, internet),
        ZohoService(database, settings, internet),
    ]
    ours: list[FromSettings] = []
    if shop := shop or shopify.connect(settings):
        ours.append(FromSettings(ShopifyService, ShopifyLink(shop, settings)))
    if hub := hub or hubspot.connect(settings):
        link = HubSpotLink(hub, settings, settings.hubspot_pipeline)
        ours.append(FromSettings(HubSpotService, link))
    return Connections(
        database,
        companies or Companies(database, standard_profile),
        safe_of(settings.secret_key),
        services,
        ours,
    )


def safe_of(secret_key: SecretStr | None) -> Safe | None:
    return Safe(secret_key.get_secret_value()) if secret_key else None
