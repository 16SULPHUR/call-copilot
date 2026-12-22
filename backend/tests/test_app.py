"""The app as a whole: does it start, refuse strangers, and match its contract?"""

from fastapi.testclient import TestClient

from call_copilot.__main__ import CONTRACT_FILE, contract
from call_copilot.app import create_app
from call_copilot.config import Settings

OUR_FRONTEND = {"Origin": "http://localhost:5173"}
ANOTHER_WEBSITE = {"Origin": "https://evil.example"}


def test_healthy_when_the_database_answers(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_says_so_when_the_database_is_down(settings: Settings) -> None:
    nothing_listens_here = "postgresql+asyncpg://nobody@127.0.0.1:1/none"
    broken = settings.model_copy(update={"database_url": nothing_listens_here})
    with TestClient(create_app(broken)) as client:
        response = client.get("/api/health", headers=OUR_FRONTEND)
    assert response.status_code == 503
    assert "PostgreSQL" in response.json()["detail"]
    # Without this header the browser would hide the message from our own frontend.
    assert response.headers["access-control-allow-origin"] == OUR_FRONTEND["Origin"]


def test_only_our_frontend_may_call(client: TestClient) -> None:
    assert client.get("/api/info", headers=OUR_FRONTEND).status_code == 200
    assert client.get("/api/info", headers=ANOTHER_WEBSITE).status_code == 403


def test_the_contract_is_up_to_date() -> None:
    """If this fails, run `python -m call_copilot contract`, then `npm run types` in frontend."""
    assert CONTRACT_FILE.read_text(encoding="utf-8") == contract()
