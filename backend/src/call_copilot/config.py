"""Settings for the backend.

Why: the same code must run on your laptop and later on AWS, where addresses and passwords differ.
So nothing like that is written into the code. It all comes from here.

How: each field below can be replaced by an environment variable named COPILOT_ plus the field name,
for example COPILOT_DATABASE_URL. A file named `.env` in the backend folder works too. The defaults
suit your laptop, so you don't need to set anything to try the project.
"""

import base64
from datetime import date, datetime
from pathlib import Path
from typing import Literal, Self
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from call_copilot.connections.safe import KEY_BYTES

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COPILOT_",
        env_file=BACKEND_DIR / ".env",
        extra="ignore",
        # An error message normally quotes what was filled in, and that could be a secret.
        hide_input_in_errors=True,
    )

    # "sandbox" turns on the simulated phone and lets the demo data be rebuilt.
    environment: Literal["sandbox", "production"] = "sandbox"

    # 127.0.0.1 means "only this computer can connect".
    host: str = "127.0.0.1"
    port: int = 8000

    database_url: str = "postgresql+asyncpg://call_copilot:call_copilot@127.0.0.1:5433/call_copilot"

    # The websites allowed to use this backend: the address of our own frontend.
    allowed_origins: list[str] = ["http://localhost:5173"]

    timezone: str = "Asia/Kolkata"
    # The country assumed for phone numbers that arrive without a country code.
    phone_country: str = "IN"

    # How fast the sample calls are played. 1 is about normal talking speed, 3 is three times that.
    play_speed: float = Field(default=1, gt=0)

    # Your key for Gemini, the AI that fills in forms. Without it everything else still works.
    # SecretStr shows up as ********** when printed, so the key can't end up in a log by accident.
    gemini_api_key: SecretStr | None = None
    ai_model: str = "gemini-3.5-flash-lite"
    # Seconds between two questions to the AI. A free account allows only a few per minute.
    ai_pause: float = Field(default=4, ge=0)

    # Opens the keys that companies save on the Connections page, see connections/safe.py. Without
    # it, nothing can be saved there. `python -m call_copilot secret-key` makes one.
    secret_key: SecretStr | None = None

    # The Shopify store with the customers and orders. Leave all three empty to use the made-up
    # company's own tables. Our keys are sent to this address, so it must be a Shopify one.
    shopify_store: str = Field(default="", pattern=r"^([a-z0-9][a-z0-9-]*\.myshopify\.com)?$")
    shopify_client_id: str = ""
    shopify_client_secret: SecretStr = SecretStr("")

    # The HubSpot account that keeps requests and earlier contact. Leave it empty to use our own
    # help desk. The pipeline is the list of steps a ticket goes through; empty means the first one.
    hubspot_key: SecretStr | None = None
    hubspot_pipeline: str = ""

    # Plays the customer when you answer the phone yourself. Only in the sandbox.
    live_model: str = "gemini-4-live"

    # Whether anybody may try the sandbox without an account. The numbers keep a crowd from using up
    # the free AI account, which the team needs as well. A sample call takes about 5 questions.
    open_demo: bool = True
    demo_visitors: int = Field(default=200, ge=0)  # at the same time
    demo_per_hour: int = Field(default=10, ge=0)  # new demos from one internet address
    demo_ai_per_visitor: int = Field(default=60, ge=0)
    demo_ai_per_day: int = Field(default=200, ge=0)  # for all visitors together

    @field_validator("secret_key")
    @classmethod
    def _is_a_real_key(cls, key: SecretStr | None) -> SecretStr | None:
        if key is None or not key.get_secret_value():
            return None
        try:
            fits = len(base64.urlsafe_b64decode(key.get_secret_value())) == KEY_BYTES
        except ValueError:
            fits = False
        if not fits:
            raise ValueError("Make it with `python -m call_copilot secret-key`, not by hand.")
        return key

    @model_validator(mode="after")
    def _all_of_shopify_or_nothing(self) -> Self:
        """With one line missing, the app would quietly show other customers than you expect."""
        lines = (self.shopify_store, self.shopify_client_id, self.shopify_client_secret)
        if any(lines) and not all(lines):
            raise ValueError("Fill in all three COPILOT_SHOPIFY_ settings, or none of them.")
        return self

    @property
    def is_sandbox(self) -> bool:
        return self.environment == "sandbox"

    @property
    def has_demo(self) -> bool:
        return self.is_sandbox and self.open_demo

    @property
    def uses_https(self) -> bool:
        """Online, everything is encrypted, and the cookie must never travel without it."""
        return all(origin.startswith("https://") for origin in self.allowed_origins)

    def today(self) -> date:
        """Today's date where the company is.

        A server on AWS usually runs on UTC, which is 5½ hours behind India. Without this, orders
        would count as one day less late every morning until 5:30.
        """
        return datetime.now(ZoneInfo(self.timezone)).date()
