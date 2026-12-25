"""The live connection: does the screen hear about everything, in the right order?"""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from call_copilot.app import create_app
from call_copilot.config import Settings
from tests.test_calls import ring

LIVE = "/api/calls/live"


def test_every_open_screen_hears_about_each_step(client: TestClient) -> None:
    with client.websocket_connect(LIVE) as one, client.websocket_connect(LIVE) as two:
        assert one.receive_json() is None  # nobody is calling yet
        assert two.receive_json() is None

        call = ring(client, "9000000001")
        for screen in (one, two):
            heard = screen.receive_json()
            assert (heard["status"], heard["customer"]["name"]) == ("ringing", "Sunita Rao")

        client.post(f"/api/calls/{call['id']}/answer")
        assert [one.receive_json()["status"], two.receive_json()["status"]] == ["active"] * 2
        client.post(f"/api/calls/{call['id']}/end")
        assert [one.receive_json()["status"], two.receive_json()["status"]] == ["ended"] * 2


def test_a_screen_that_reconnects_gets_the_call_back(client: TestClient) -> None:
    call = ring(client, "9000000002")
    client.post(f"/api/calls/{call['id']}/answer")
    with client.websocket_connect(LIVE) as screen:
        back = screen.receive_json()
    assert (back["id"], back["status"]) == (call["id"], "active")


def test_an_ended_call_does_not_come_back(client: TestClient) -> None:
    client.post(f"/api/calls/{ring(client, '9000000002')['id']}/end")
    with client.websocket_connect(LIVE) as screen:
        assert screen.receive_json() is None


def test_another_website_cannot_listen_in(client: TestClient) -> None:
    ring(client, "9000000001")
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(LIVE, headers={"Origin": "https://evil.example"}),
    ):
        pass


def test_without_a_database_the_screen_is_told_to_try_again_later(
    settings: Settings, cookies: dict[str, str]
) -> None:
    nobody_listens_here = "postgresql+asyncpg://nobody@127.0.0.1:1/nothing"
    broken = settings.model_copy(update={"database_url": nobody_listens_here})
    with (
        TestClient(create_app(broken), cookies=cookies) as client,
        client.websocket_connect(LIVE) as screen,
        pytest.raises(WebSocketDisconnect) as closed,
    ):
        screen.receive_json()
    assert closed.value.code == 1013
