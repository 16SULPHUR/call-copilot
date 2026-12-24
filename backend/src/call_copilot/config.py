"""Settings for the backend.

Why: the same code must run on your laptop and later on AWS, where addresses and passwords differ.
So nothing like that is written into the code. It all comes from here.

How: each field below can be replaced by an environment variable named COPILOT_ plus the field name,
for example COPILOT_DATABASE_URL. A file named `.env` in the backend folder works too. The defaults
suit your laptop, so you don't need to set anything to try the project.
"""

from datetime import date, datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COPILOT_", env_file=BACKEND_DIR / ".env", extra="ignore"
    )

    # "sandbox" turns on the simulated phone and lets the demo data be rebuilt.
    environment: Literal["sandbox", "production"] = "sandbox"

    # 127.0.0.1 means "only this computer can connect". There is no login yet, so keep it that way.
    host: str = "127.0.0.1"
    port: int = 8000

    database_url: str = "postgresql+asyncpg://call_copilot:call_copilot@127.0.0.1:5433/call_copilot"

    # The websites allowed to use this backend: the address of our own frontend.
    allowed_origins: list[str] = ["http://localhost:5173"]

    company_name: str = "Sandbox Home Appliances"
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

    # Plays the customer when you answer the phone yourself. Only in the sandbox.
    live_model: str = "gemini-4-live"

    @property
    def is_sandbox(self) -> bool:
        return self.environment == "sandbox"

    def today(self) -> date:
        """Today's date where the company is.

        A server on AWS usually runs on UTC, which is 5½ hours behind India. Without this, orders
        would count as one day less late every morning until 5:30.
        """
        return datetime.now(ZoneInfo(self.timezone)).date()
