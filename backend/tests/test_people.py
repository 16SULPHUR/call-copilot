"""Login: who gets in, who doesn't, and what each of them may see and do."""

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select, update
from starlette.websockets import WebSocketDisconnect

from call_copilot.api import signed_in
from call_copilot.app import create_app
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.people.passwords import hash_password, is_right, temporary_password
from call_copilot.people.sessions import Sessions
from call_copilot.people.tables import TEAM, PersonRow, Role, SessionRow
from call_copilot.people.team import Team
from call_copilot.people.throttle import Throttle, TooOftenError
from tests.conftest import COOKIE, TESTER, open_database
from tests.test_calls import ring
from tests.test_live import LIVE

SUNITA = "+919000000001"
PASSWORD = "three random words"  # noqa: S105 (only for the tests)
OUR_FRONTEND = {"Origin": "http://localhost:5173"}


def in_database[Answer](work: Callable[[Database], Awaitable[Answer]]) -> Answer:
    async def run() -> Answer:
        async with open_database() as database:
            return await work(database)

    return asyncio.run(run())


@pytest.fixture
def stranger(client: TestClient) -> TestClient:
    """The same backend, in a browser where nobody has signed in."""
    return browser(client)


def browser(client: TestClient) -> TestClient:
    """Another browser, without cookies, that talks to the same running backend."""
    other = TestClient(client.app)
    other.portal = client.portal  # the thread that the backend runs in
    return other


def sign_in(client: TestClient, email: str, password: str) -> Response:
    return client.post("/api/session", json={"email": email, "password": password})


def add(client: TestClient, email: str = "ravi@example.com", role: str = "support") -> Any:
    reply = client.post("/api/team", json={"name": "Ravi", "email": email, "role": role})
    assert reply.status_code == 200, reply.text
    return reply.json()


def colleague(client: TestClient, email: str = "ravi@example.com") -> TestClient:
    """A browser where a new support person has signed in and chosen a password."""
    given = add(client, email)["password"]
    theirs = browser(client)
    assert sign_in(theirs, email, given).json()["must_change_password"]
    new = {"current": given, "new": PASSWORD}
    assert not theirs.post("/api/session/password", json=new).json()["must_change_password"]
    return theirs


# ---------- Strangers ----------


def test_a_stranger_gets_in_nowhere(stranger: TestClient) -> None:
    """Walks through every address there is, so a new one can't be forgotten."""
    public = {
        ("GET", "/api/health"),
        ("GET", "/api/info"),
        ("GET", "/api/session"),
        ("POST", "/api/session"),
        ("POST", "/api/session/demo"),
        ("POST", "/api/session/end"),
    }
    seen = set()
    for path, methods in stranger.get("/openapi.json").json()["paths"].items():
        for method in map(str.upper, methods):
            seen.add((method, path))
            if (method, path) in public:
                continue
            address = re.sub(r"\{call_id\}", str(uuid4()), path)
            address = re.sub(r"\{\w+\}", "1", address)
            assert stranger.request(method, address).status_code == 401, (method, path)
    assert public < seen
    assert len(seen) > 25


@pytest.mark.parametrize("address", [LIVE, "/api/sandbox/line"])
def test_a_stranger_hears_nothing(stranger: TestClient, address: str) -> None:
    with (
        stranger.websocket_connect(address) as screen,
        pytest.raises(WebSocketDisconnect) as closed,
    ):
        screen.receive_text()
    assert closed.value.code == signed_in.SIGNED_OUT


def test_a_made_up_or_expired_cookie_is_worth_nothing(client: TestClient) -> None:
    assert client.get("/api/overview").status_code == 200

    async def expire(database: Database) -> None:
        async with database.begin() as session:
            past = datetime.now(UTC) - timedelta(seconds=1)
            await session.execute(update(SessionRow).values(expires_at=past))

    in_database(expire)
    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/session").json() is None
    client.cookies.set(COOKIE, "made up")
    assert client.get("/api/overview").status_code == 401


# ---------- Signing in ----------


def test_signing_in_and_out(client: TestClient, stranger: TestClient) -> None:
    given = add(client)["password"]
    # The email works however it is typed. The password must be exact.
    assert sign_in(stranger, "ravi@example.com", given.upper()).status_code == 422
    reply = sign_in(stranger, " Ravi@Example.com ", given)
    assert reply.json()["name"] == "Ravi"
    cookie = reply.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert stranger.get("/api/session").json()["email"] == "ravi@example.com"

    old = stranger.cookies[COOKIE]
    stranger.post("/api/session/end")
    assert stranger.get("/api/session").json() is None
    # Not only the browser forgot it. A copy of the cookie is worthless, too.
    stranger.cookies.set(COOKIE, old)
    assert stranger.get("/api/session").json() is None


def test_the_cookie_only_travels_encrypted_when_we_are_online(
    settings: Settings, cookies: dict[str, str]
) -> None:
    online = settings.model_copy(update={"allowed_origins": ["https://copilot.example"]})
    with TestClient(create_app(online), base_url="https://testserver") as client:
        assert (
            "secure"
            in client.post("/api/session/demo", json={"company": "appliances"})
            .headers["set-cookie"]
            .lower()
        )


def test_a_wrong_email_and_a_wrong_password_look_the_same(client: TestClient) -> None:
    colleague(client)
    unknown = sign_in(browser(client), "nobody@example.com", PASSWORD)
    wrong = sign_in(browser(client), "ravi@example.com", "something else")
    assert (unknown.status_code, unknown.json()) == (wrong.status_code, wrong.json())


def test_guessing_is_slowed_down(client: TestClient, stranger: TestClient) -> None:
    colleague(client)
    guesses = [sign_in(stranger, "ravi@example.com", f"guess {n}").status_code for n in range(6)]
    assert guesses == [422] * 5 + [429]
    # Now even the right password is refused for a while, or guessing would still pay off.
    assert sign_in(stranger, "ravi@example.com", PASSWORD).status_code == 429


def test_old_tries_are_forgotten(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 1000.0
    clock = SimpleNamespace(monotonic=lambda: now)
    monkeypatch.setattr("call_copilot.people.throttle.time", clock)
    throttle = Throttle(tries=2, minutes=1, message="slow down")
    for _ in range(2):
        throttle.check("a")
        throttle.count("a")
    with pytest.raises(TooOftenError):
        throttle.check("a")
    throttle.check("b")
    now += 61
    throttle.check("a")


def test_passwords_are_never_stored(client: TestClient) -> None:
    given = add(client)["password"]

    async def saved(database: Database) -> tuple[str | None, list[str]]:
        async with database.session() as session:
            row = await session.scalar(
                select(PersonRow).where(PersonRow.email == "ravi@example.com")
            )
            assert row
            return row.password_hash, list(await session.scalars(select(SessionRow.fingerprint)))

    password_hash, fingerprints = in_database(saved)
    assert password_hash
    assert given not in password_hash
    assert client.cookies[COOKIE] not in fingerprints


def test_the_same_password_never_looks_the_same() -> None:
    async def run() -> None:
        one, two = await hash_password(PASSWORD), await hash_password(PASSWORD)
        assert one != two
        assert await is_right(PASSWORD, one)
        assert await is_right(PASSWORD, two)
        assert not await is_right(PASSWORD + " ", one)
        assert not await is_right(PASSWORD, None)

    asyncio.run(run())
    assert len({temporary_password() for _ in range(50)}) == 50


# ---------- Passwords and the team ----------


def test_a_temporary_password_only_lets_you_choose_your_own(client: TestClient) -> None:
    given, theirs = add(client)["password"], browser(client)
    sign_in(theirs, "ravi@example.com", given)
    assert theirs.get("/api/overview").status_code == 403
    with theirs.websocket_connect(LIVE) as screen, pytest.raises(WebSocketDisconnect):
        screen.receive_text()

    def change(new: str, current: str = given) -> int:
        body = {"current": current, "new": new}
        return theirs.post("/api/session/password", json=body).status_code

    assert change("short") == 422
    assert change("aaaaaaaaaaaaaa") == 422
    assert change(given) == 422
    assert change(PASSWORD, current="wrong") == 422
    assert change(PASSWORD) == 200
    assert theirs.get("/api/overview").status_code == 200


def test_a_new_password_ends_all_other_sessions(client: TestClient) -> None:
    here = colleague(client)
    elsewhere = browser(client)
    sign_in(elsewhere, "ravi@example.com", PASSWORD)
    here.post("/api/session/password", json={"current": PASSWORD, "new": "four more random words"})
    assert here.get("/api/session").json()
    assert elsewhere.get("/api/session").json() is None


def test_only_an_admin_manages_the_team(client: TestClient) -> None:
    ravi = colleague(client)
    assert ravi.get("/api/team").status_code == 403
    assert ravi.post(f"/api/team/{TESTER}/password").status_code == 403
    names = {person["name"]: person for person in client.get("/api/team").json()}
    # "Before login" owns the old calls. It is not a real person, so it isn't in the list.
    assert set(names) == {"Ravi", "Tess Ter"}
    assert "password" not in str(names).replace("must_change_password", "")


def test_mistakes_in_the_team_are_explained(client: TestClient) -> None:
    def try_to_add(name: str, email: str, role: str = "support") -> int:
        body = {"name": name, "email": email, "role": role}
        return client.post("/api/team", json=body).status_code

    add(client)
    assert try_to_add("Other", "RAVI@example.com") == 409
    assert try_to_add("  ", "a@example.com") == 422
    assert try_to_add("Other", "not an email") == 422
    assert try_to_add("Other", "a@example.com", "visitor") == 422
    # An admin can't lock everybody out by accident.
    me = {"role": "support", "active": True}
    assert client.post(f"/api/team/{TESTER}", json=me).status_code == 409
    assert client.post("/api/team/999999", json=me).status_code == 404


def test_whoever_is_switched_off_is_out_at_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(signed_in, "CHECK_AGAIN", 0.05)
    ravi = colleague(client)
    ravi_id = next(p["id"] for p in client.get("/api/team").json() if p["name"] == "Ravi")
    ring(ravi, SUNITA)
    with ravi.websocket_connect(LIVE) as screen:
        assert screen.receive_json()["status"] == "ringing"
        off = {"role": "support", "active": False}
        assert client.post(f"/api/team/{ravi_id}", json=off).status_code == 200
        with pytest.raises(WebSocketDisconnect) as closed:
            screen.receive_text()
    assert closed.value.code == signed_in.SIGNED_OUT
    assert ravi.get("/api/overview").status_code == 401
    assert sign_in(browser(client), "ravi@example.com", PASSWORD).status_code == 422
    # Their call has ended, and it still says who took it.
    calls = client.get("/api/history").json()["calls"]
    assert [call["handled_by"] for call in calls] == ["Ravi"]


def test_the_first_admin_is_made_on_the_command_line(settings: Settings) -> None:
    async def run(database: Database) -> list[tuple[str, Role, bool]]:
        sessions = Sessions(database)
        team = Team(database, sessions)
        await team.make_admin(TEAM, "Asha", "Asha@example.com", PASSWORD)
        await team.make_admin(
            TEAM, "Asha", "asha@example.com", "another good password"
        )  # forgot it
        secret = await sessions.sign_in("asha@example.com", "another good password", "here")
        admin = await sessions.who(secret)
        return [(p.name, p.role, p.active) for p in await team.everyone(admin) if p.name == "Asha"]

    assert in_database(run) == [("Asha", Role.ADMIN, True)]


# ---------- Two people at once ----------


def test_two_people_take_calls_at_the_same_time(client: TestClient) -> None:
    ravi = colleague(client)
    with client.websocket_connect(LIVE) as mine, ravi.websocket_connect(LIVE) as his:
        assert mine.receive_json() is None
        assert his.receive_json() is None
        my_call, his_call = ring(client, SUNITA), ring(ravi, "9000000002")
        assert mine.receive_json()["customer"]["name"] == "Sunita Rao"
        assert his.receive_json()["customer"]["name"] == "Imran Qureshi"
        # Not even an admin can touch a colleague's call, and "it exists" is already too much.
        for one, other in ((client, his_call), (ravi, my_call)):
            for action in ("answer", "end", "form/discard", "summary/skip"):
                assert one.post(f"/api/calls/{other['id']}/{action}").status_code == 404
        assert ravi.post(f"/api/calls/{his_call['id']}/answer").json()["status"] == "active"


def test_support_people_only_find_their_own_calls(client: TestClient) -> None:
    ravi = colleague(client)
    mine, his = ring(client, SUNITA), ring(ravi, "9000000002")
    client.post(f"/api/calls/{mine['id']}/end")
    ravi.post(f"/api/calls/{his['id']}/end")

    def names(client: TestClient) -> list[str]:
        return [c["customer_name"] for c in client.get("/api/history").json()["calls"]]

    assert names(client) == ["Imran Qureshi", "Sunita Rao"]  # an admin sees everybody's
    assert names(ravi) == ["Imran Qureshi"]
    assert client.get(f"/api/history/{his['id']}").json()["handled_by"] == "Ravi"
    assert ravi.get(f"/api/history/{mine['id']}").status_code == 404


def test_the_log_never_says_who_people_are(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG", logger="call_copilot")
    colleague(client)
    sign_in(browser(client), "ravi@example.com", "a wrong password")
    client.get("/api/customers/1")
    assert "signed in" in caplog.text
    assert f"person {TESTER} opened customer 1" in caplog.text
    for secret in ("ravi", "Ravi", PASSWORD, "a wrong password", "Sunita"):
        assert secret not in caplog.text


def test_the_browser_may_send_the_cookie(client: TestClient) -> None:
    reply = client.get("/api/session", headers=OUR_FRONTEND)
    assert reply.headers["access-control-allow-credentials"] == "true"
