"""Commands you can type:

python -m call_copilot serve      start the backend
python -m call_copilot contract   write down the shape of our data for the frontend
"""

import argparse
import json
import logging

import uvicorn

from call_copilot.app import create_app
from call_copilot.config import BACKEND_DIR, Settings

CONTRACT_FILE = BACKEND_DIR.parent / "contract" / "openapi.json"


def contract() -> str:
    """Every address, input and output of this backend, as standard OpenAPI text.

    The frontend's TypeScript types are generated from this. That is how two apps that share no code
    still agree on what the data looks like.
    """
    schema = create_app(Settings(_env_file=None)).openapi()  # type: ignore[call-arg]
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m call_copilot")
    parser.add_argument("command", choices=["serve", "contract"])
    command = parser.parse_args().command

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    if command == "contract":
        CONTRACT_FILE.parent.mkdir(exist_ok=True)
        CONTRACT_FILE.write_text(contract(), encoding="utf-8", newline="\n")
        print(f"Wrote {CONTRACT_FILE}")
    else:
        settings = Settings()
        uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
