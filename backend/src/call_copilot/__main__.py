"""Commands you can type:

python -m call_copilot serve      start the backend
python -m call_copilot reset      create the tables if needed, and rebuild the demo customers,
                                  also in the Shopify store if you connected one. Accounts stay
python -m call_copilot add-admin  make an account for yourself, or choose a new password for it.
                                  With --company internet, at that sample company
python -m call_copilot connect-hubspot
                                  add the fields we need to your HubSpot account, once
python -m call_copilot secret-key add a secret key to backend/.env, so that the Connections page can
                                  save the keys of other systems
python -m call_copilot forget-connections
                                  throw away connections that can't be opened any more, because
                                  the secret key is gone
python -m call_copilot migrate    only bring the tables up to date (what a real deployment runs)
python -m call_copilot contract   write down the shape of our data for the frontend
python -m call_copilot record     let Gemini speak new sentences of the sample calls
"""

import argparse
import asyncio
import getpass
import json
import logging
from pathlib import Path

import uvicorn

from call_copilot.app import create_app
from call_copilot.config import BACKEND_DIR, Settings
from call_copilot.connections.choices import connections, safe_of
from call_copilot.connections.manager import forget, unreadable
from call_copilot.connections.safe import new_secret_key
from call_copilot.connections.tables import Kind
from call_copilot.database import DATABASE_DOWN, Database, is_up_to_date, migrate
from call_copilot.directory import CompanyDownError
from call_copilot.errors import BadValueError, ConflictError
from call_copilot.hubspot import client as hubspot
from call_copilot.hubspot.fields import prepare
from call_copilot.people.sessions import Sessions
from call_copilot.people.tables import TEAM
from call_copilot.people.team import Team
from call_copilot.sandbox import demo_data, recordings
from call_copilot.sandbox.companies import COMPANIES
from call_copilot.shopify.connection import ShopifyLink
from call_copilot.shopify.demo_store import ShopifyDemoStore

CONTRACT_FILE = BACKEND_DIR.parent / "contract" / "openapi.json"


def serve(settings: Settings) -> None:
    # Checked here so that a missing table is explained now, not by an error during the first call.
    if not is_up_to_date(settings.database_url):
        raise SystemExit(
            "The database isn't set up yet, or was made by an older version. "
            "From the project folder, run:\n"
            "  uv run --directory backend python -m call_copilot reset"
        )
    if asyncio.run(_unreadable(settings)):
        raise SystemExit(
            "Some saved connections can't be opened, because COPILOT_SECRET_KEY is missing or not "
            "the one they were saved with.\n"
            "Put the old key back into backend/.env. If it is lost, this forgets them, and you can "
            "connect them again:\n"
            "  uv run --directory backend python -m call_copilot forget-connections"
        )
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        # When stopping, wait for open pages only so long. Without a limit, a single browser that
        # has gone silent keeps the old backend from ending, and the new one from starting.
        timeout_graceful_shutdown=10,
    )


async def _unreadable(settings: Settings, forget_them: bool = False) -> int:
    """How many connections can't be opened. `forget_them` also deletes these."""
    database = Database(settings.database_url)
    try:
        found = await unreadable(database, safe_of(settings.secret_key))
        if forget_them:
            await forget(database, found)
        return len(found)
    finally:
        await database.close()


def secret_key(settings: Settings, file: Path = BACKEND_DIR / ".env") -> None:
    """Adds the key to the settings file. It is never shown, so it can't end up in a chat."""
    if settings.secret_key:
        print("There is a secret key already. Connections saved with it need it, so it stays.")
        return
    before = file.read_text(encoding="utf-8") if file.exists() else ""
    start = "" if not before or before.endswith("\n") else "\n"
    with file.open("a", encoding="utf-8", newline="\n") as end:
        end.write(f"{start}COPILOT_SECRET_KEY={new_secret_key()}\n")
    print("Added a secret key to backend/.env. Keep a copy of that file. Now restart the backend.")


def reset(settings: Settings) -> None:
    if not settings.is_sandbox:
        raise SystemExit("Refused: reset deletes everything, so it only works in the sandbox.")
    migrate(settings.database_url)

    async def rebuild() -> None:
        database = Database(settings.database_url)
        connected = connections(database, settings)
        try:
            link = await connected.link(TEAM, Kind.STORE)
            store = None
            if isinstance(link, ShopifyLink):
                store = ShopifyDemoStore(link.shop, settings.timezone)
            if store:
                print("Filling the Shopify store. This takes up to 2 minutes.")
            await demo_data.rebuild(database, settings.today(), store)
        finally:
            await connected.close()
            await database.close()

    asyncio.run(rebuild())
    print("The demo customers are ready.")


def connect_hubspot(settings: Settings) -> None:
    hub = hubspot.connect(settings)
    if hub is None:
        raise SystemExit("Put your HubSpot key into backend/.env first. The README explains how.")

    async def add_fields() -> int:
        try:
            return await prepare(hub)
        finally:
            await hub.close()

    added = asyncio.run(add_fields())
    print(
        f"HubSpot is ready. {added} fields were added." if added else "HubSpot was ready already."
    )


def add_admin(settings: Settings, company: str) -> None:
    """The first account can't be made on the website: there is nobody yet who may do that.

    Whoever can type commands on the server owns it anyway, so here it is safe.
    """
    migrate(settings.database_url)
    name = input("Your name: ")
    email = input("Your email address (we never send anything to it): ")
    # Doesn't show what you type, and so it can't end up in the terminal's history either.
    password = getpass.getpass("A password, at least 10 characters. You won't see it: ")
    if getpass.getpass("The same password again: ") != password:
        raise SystemExit("The two passwords are different. Nothing was saved.")

    async def add() -> None:
        database = Database(settings.database_url)
        try:
            team = Team(database, Sessions(database))
            workspace = await team.workspace_of(company)
            if workspace is None:
                workspace = await demo_data.open_company(database, company, settings.today())
            await team.make_admin(workspace, name, email, password)
        finally:
            await database.close()

    try:
        asyncio.run(add())
    except (BadValueError, ConflictError) as error:
        raise SystemExit(f"{error} Nothing was saved.") from None
    print("Done. You can sign in now.")


def contract() -> str:
    """Every address, input and output of this backend, as standard OpenAPI text.

    The frontend's TypeScript types are generated from this. That is how two apps that share no code
    still agree on what the data looks like.
    """
    schema = create_app(Settings(_env_file=None)).openapi()  # type: ignore[call-arg]
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def write_contract() -> None:
    CONTRACT_FILE.parent.mkdir(exist_ok=True)
    CONTRACT_FILE.write_text(contract(), encoding="utf-8", newline="\n")
    print(f"Wrote {CONTRACT_FILE}")


def record(settings: Settings) -> None:
    if settings.gemini_api_key is None:
        raise SystemExit("Recording voices needs a Gemini key. The README explains how to add one.")
    asyncio.run(recordings.record(settings.gemini_api_key.get_secret_value()))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m call_copilot")
    parser.add_argument(
        "command",
        choices=[
            "serve",
            "reset",
            "add-admin",
            "connect-hubspot",
            "secret-key",
            "forget-connections",
            "migrate",
            "contract",
            "record",
        ],
    )
    parser.add_argument(
        "--company", choices=COMPANIES, default="appliances", help="for add-admin: whose admin"
    )
    arguments = parser.parse_args()
    chosen = arguments.command

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # Alembic, which updates the tables, announces every small step. Only its warnings matter here.
    logging.getLogger("alembic").setLevel(logging.WARNING)
    # Gemini and Shopify would add a line for each question. Our own lines say what came of it.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    settings = Settings()
    try:
        match chosen:
            case "serve":
                serve(settings)
            case "reset":
                reset(settings)
            case "add-admin":
                add_admin(settings, arguments.company)
            case "connect-hubspot":
                connect_hubspot(settings)
            case "secret-key":
                secret_key(settings)
            case "forget-connections":
                gone = asyncio.run(_unreadable(settings, forget_them=True))
                print(f"Forgot {gone} connections. The others stay.")
            case "migrate":
                migrate(settings.database_url)
            case "contract":
                write_contract()
            case "record":
                record(settings)
    except CompanyDownError as error:
        raise SystemExit(str(error)) from None
    except DATABASE_DOWN as error:
        raise SystemExit(
            f"Can't use the database ({type(error).__name__}).\n"
            "Is PostgreSQL running, and did you run setup_database.sql? The README has both steps."
        ) from None


if __name__ == "__main__":
    main()
