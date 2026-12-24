"""Commands you can type:

python -m call_copilot serve      start the backend
python -m call_copilot reset      create the tables if needed, and rebuild the demo customers
python -m call_copilot migrate    only bring the tables up to date (what a real deployment runs)
python -m call_copilot contract   write down the shape of our data for the frontend
python -m call_copilot record     let Gemini speak new sentences of the sample calls
"""

import argparse
import asyncio
import json
import logging

import uvicorn

from call_copilot.app import create_app
from call_copilot.config import BACKEND_DIR, Settings
from call_copilot.database import DATABASE_DOWN, Database, is_up_to_date, migrate
from call_copilot.sandbox import demo_data, recordings

CONTRACT_FILE = BACKEND_DIR.parent / "contract" / "openapi.json"


def serve(settings: Settings) -> None:
    # Checked here so that a missing table is explained now, not by an error during the first call.
    if not is_up_to_date(settings.database_url):
        raise SystemExit(
            "The database isn't set up yet, or was made by an older version. "
            "From the project folder, run:\n"
            "  uv run --directory backend python -m call_copilot reset"
        )
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


def reset(settings: Settings) -> None:
    if not settings.is_sandbox:
        raise SystemExit("Refused: reset deletes everything, so it only works in the sandbox.")
    migrate(settings.database_url)

    async def rebuild() -> None:
        database = Database(settings.database_url)
        await demo_data.rebuild(database, settings.today())
        await database.close()

    asyncio.run(rebuild())
    print("The demo customers are ready.")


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
    parser.add_argument("command", choices=["serve", "reset", "migrate", "contract", "record"])
    chosen = parser.parse_args().command

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # Alembic, which updates the tables, announces every small step. Only its warnings matter here.
    logging.getLogger("alembic").setLevel(logging.WARNING)
    # The Gemini library adds a line for each question. Our own lines already say what came of it.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    settings = Settings()
    try:
        match chosen:
            case "serve":
                serve(settings)
            case "reset":
                reset(settings)
            case "migrate":
                migrate(settings.database_url)
            case "contract":
                write_contract()
            case "record":
                record(settings)
    except DATABASE_DOWN as error:
        raise SystemExit(
            f"Can't use the database ({type(error).__name__}).\n"
            "Is PostgreSQL running, and did you run setup_database.sql? The README has both steps."
        ) from None


if __name__ == "__main__":
    main()
